"""
KnowledgeService — all business logic lives here.

The API endpoints are thin: they validate input, call this service, return output.
This service handles:
  - Running the extraction pipeline on a RawChunk
  - Embedding and saving KnowledgeUnits to Postgres
  - Semantic search over published units
  - Approving / rejecting DRAFT units
"""

import asyncio
import logging
from uuid import UUID

import voyageai
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.extraction.pipeline import extraction_graph, ExtractionState
from app.models.knowledge_unit import KnowledgeUnit
from app.schemas.knowledge_unit import SearchResult, KnowledgeUnitResponse
from connectors.base import RawChunk

logger = logging.getLogger(__name__)

voyage_client = voyageai.AsyncClient(api_key=settings.voyage_api_key)


class KnowledgeService:

    def __init__(self, db: AsyncSession):
        self.db = db

    # ── Ingestion ──────────────────────────────────────────────────────────────

    async def process_chunk(self, chunk: RawChunk, department: str = "IT/Tech") -> KnowledgeUnit | None:
        """
        Run the full extraction pipeline on one RawChunk.
        Returns the saved KnowledgeUnit (DRAFT status) or None if the chunk
        had nothing worth extracting.

        Skips chunks whose source_url already exists in the DB — safe to re-run
        ingestion without creating duplicates.

        Flow:
          RawChunk → dedupe check → LangGraph (classify → extract) → embed → save to DB
        """
        # Deduplicate — skip if we already have a unit from this exact PR
        existing = await self.db.execute(
            select(KnowledgeUnit).where(KnowledgeUnit.source_url == chunk.source_url)
        )
        if existing.scalar_one_or_none():
            logger.debug(f"Skipping already-ingested: {chunk.source_url}")
            return None

        # Build the initial state for the LangGraph pipeline
        initial_state: ExtractionState = {
            "pr_title": chunk.metadata.get("title", ""),
            "pr_description": chunk.metadata.get("description", ""),
            "pr_diff": chunk.metadata.get("diff", ""),
            "review_comments": chunk.metadata.get("review_comments", ""),
            "source_url": chunk.source_url,
            "is_extractable": False,
            "classify_reason": "",
            "extracted": None,
            "error": None,
        }

        # Run the graph — this does classify, and optionally extract
        final_state = await extraction_graph.ainvoke(initial_state)

        # Nothing worth extracting
        if not final_state.get("is_extractable") or not final_state.get("extracted"):
            logger.debug(f"Skipped: {chunk.source_url} — {final_state.get('classify_reason')}")
            return None

        extracted = final_state["extracted"]

        # Generate embedding for semantic search
        embedding = await self._embed(extracted["title"] + " " + extracted["body"])

        # Build and save the KnowledgeUnit
        unit = KnowledgeUnit(
            type=extracted["type"],
            title=extracted["title"],
            body=extracted["body"],
            confidence=extracted.get("confidence", 0.0),
            source_type=chunk.source_type,
            source_url=chunk.source_url,
            raw_source=chunk.text[:5000],   # Store first 5k chars of original
            author=chunk.author,
            entities=extracted.get("entities", []),
            department=department,
            status="DRAFT",                  # Always starts as DRAFT — human reviews it
            embedding=embedding,
        )

        self.db.add(unit)
        await self.db.commit()
        await self.db.refresh(unit)

        logger.info(f"Saved DRAFT: '{unit.title}' (confidence={unit.confidence:.2f})")
        return unit

    # ── Search ─────────────────────────────────────────────────────────────────

    async def search(
        self,
        query: str,
        limit: int = 10,
        type_filter: str | None = None,
        status: str = "PUBLISHED",
    ) -> list[SearchResult]:
        """
        Semantic search over knowledge units using cosine similarity on embeddings.
        Only returns PUBLISHED units by default (what agents see).
        Use status="DRAFT" to search drafts during review.
        """
        query_embedding = await self._embed(query)

        # pgvector cosine distance operator: <=>
        # We convert distance to similarity: similarity = 1 - distance
        sql = text("""
            SELECT *, 1 - (embedding <=> CAST(:embedding AS vector)) AS similarity
            FROM knowledge_units
            WHERE status = :status
              AND (CAST(:type_filter AS TEXT) IS NULL OR type = :type_filter)
            ORDER BY embedding <=> CAST(:embedding AS vector)
            LIMIT :limit
        """)

        result = await self.db.execute(sql, {
            "embedding": str(query_embedding),
            "status": status,
            "type_filter": type_filter,
            "limit": limit,
        })

        rows = result.mappings().all()

        return [
            SearchResult(
                unit=KnowledgeUnitResponse.model_validate(dict(row)),
                similarity=float(row["similarity"]),
            )
            for row in rows
        ]

    # ── CRUD ───────────────────────────────────────────────────────────────────

    async def list_units(self, status: str | None = None, department: str | None = None, limit: int = 50) -> list[KnowledgeUnit]:
        """List knowledge units, optionally filtered by status and/or department."""
        q = select(KnowledgeUnit).order_by(KnowledgeUnit.created_at.desc()).limit(limit)
        if status:
            q = q.where(KnowledgeUnit.status == status)
        if department:
            q = q.where(KnowledgeUnit.department == department)
        result = await self.db.execute(q)
        return list(result.scalars().all())

    async def get_unit(self, unit_id: UUID) -> KnowledgeUnit | None:
        """Fetch one knowledge unit by ID."""
        result = await self.db.execute(
            select(KnowledgeUnit).where(KnowledgeUnit.id == unit_id)
        )
        return result.scalar_one_or_none()

    async def approve_unit(
        self, unit_id: UUID, title: str | None = None, body: str | None = None
    ) -> KnowledgeUnit | None:
        """
        Approve a DRAFT unit — optionally edit title/body first, then publish.
        PUBLISHED units are visible to agents via the search and get endpoints.
        """
        unit = await self.get_unit(unit_id)
        if not unit:
            return None

        if title:
            unit.title = title
        if body:
            unit.body = body
            # Re-embed with updated body
            unit.embedding = await self._embed(unit.title + " " + unit.body)

        unit.status = "PUBLISHED"
        await self.db.commit()
        await self.db.refresh(unit)
        return unit

    async def reject_unit(self, unit_id: UUID) -> KnowledgeUnit | None:
        """Reject a DRAFT unit — marks it so it won't show up in review queues."""
        unit = await self.get_unit(unit_id)
        if not unit:
            return None
        unit.status = "REJECTED"
        await self.db.commit()
        await self.db.refresh(unit)
        return unit

    # ── Helpers ────────────────────────────────────────────────────────────────

    async def _embed(self, text: str) -> list[float]:
        """
        Generate a 512-dim embedding vector using Voyage AI (voyage-3-lite).
        Retries with backoff on rate limit errors — Voyage free tier is 3 RPM.
        Add a payment method at dash.voyageai.com to unlock standard rate limits.
        """
        for attempt in range(5):
            try:
                result = await voyage_client.embed(
                    [text[:8000]],
                    model=settings.embedding_model,
                )
                return result.embeddings[0]
            except Exception as e:
                if "rate" in str(e).lower() and attempt < 4:
                    wait = 20 * (attempt + 1)  # 20s, 40s, 60s, 80s
                    logger.warning(f"Voyage rate limit hit — waiting {wait}s (attempt {attempt + 1}/5)")
                    await asyncio.sleep(wait)
                else:
                    raise
