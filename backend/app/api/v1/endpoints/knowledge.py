"""
REST endpoints for Company Brain.

POST /ingest/github        — kick off ingestion from a GitHub repo
GET  /                     — list all knowledge units (with optional status filter)
GET  /{id}                 — get one knowledge unit
POST /search               — semantic search over published units
POST /{id}/approve         — publish a DRAFT (with optional edits)
POST /{id}/reject          — reject a DRAFT
"""

import asyncio
import logging
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db, AsyncSessionLocal
from app.core.skill_compiler import SkillCompiler
from app.schemas.knowledge_unit import (
    IngestGitHubRequest,
    IngestResponse,
    KnowledgeUnitResponse,
    SearchRequest,
    SearchResult,
    ApproveRequest,
)
from app.services.knowledge_service import KnowledgeService
from connectors.github.pr_connector import GitHubPRConnector
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()

# ── Debounced skill refresh ───────────────────────────────────────────────────
# Instead of one LLM call per approval, we wait 30s after the last approval
# and fire a single call. Rapid approvals get batched automatically.
#
# _pending_skill_refresh holds the currently scheduled task (or None).
# Each new approval cancels the old task and schedules a fresh 30s countdown.

_pending_skill_refresh: asyncio.Task | None = None
SKILL_REFRESH_DEBOUNCE_SECONDS = 30


async def _do_refresh():
    """Wait for the debounce window, then regenerate the skill file."""
    await asyncio.sleep(SKILL_REFRESH_DEBOUNCE_SECONDS)
    try:
        async with AsyncSessionLocal() as db:
            await SkillCompiler().generate_coding_style_skill(db)
        logger.info("coding_style.skill.md refreshed (debounced)")
    except Exception as e:
        logger.warning(f"Skill refresh failed (non-fatal): {e}")


def _schedule_skill_refresh():
    """
    Cancel any pending skill refresh and start a new 30s countdown.
    Called on every CONVENTION/DECISION approval — only the last one
    in a burst actually triggers the LLM call.
    """
    global _pending_skill_refresh

    if _pending_skill_refresh and not _pending_skill_refresh.done():
        _pending_skill_refresh.cancel()
        logger.debug("Skill refresh debounced — timer reset")

    _pending_skill_refresh = asyncio.create_task(_do_refresh())


@router.post("/ingest/github", response_model=IngestResponse)
async def ingest_github(
    body: IngestGitHubRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Fetch closed PRs from a GitHub repo and run the extraction pipeline.
    Creates KnowledgeUnits in DRAFT status — human review required before publish.

    This can take a few minutes for large repos (LLM call per PR).
    """
    connector = GitHubPRConnector(
        repo=body.repo,
        token=settings.github_token,
        max_prs=body.max_prs,
    )
    service = KnowledgeService(db)

    chunks = await connector.fetch_chunks()

    extracted = 0
    skipped = 0
    errors = 0

    for chunk in chunks:
        try:
            unit = await service.process_chunk(chunk, department=body.department)
            if unit:
                extracted += 1
            else:
                skipped += 1
        except Exception:
            errors += 1

    return IngestResponse(
        repo=body.repo,
        prs_processed=len(chunks),
        units_extracted=extracted,
        units_skipped=skipped,
        errors=errors,
    )


@router.get("/", response_model=list[KnowledgeUnitResponse])
async def list_knowledge(
    status: str | None = Query(default=None, description="Filter by status: DRAFT | PUBLISHED | REJECTED"),
    department: str | None = Query(default=None, description="Filter by department: IT/Tech | HR | Operations | Sales | General"),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """List knowledge units, optionally filtered by status and/or department."""
    service = KnowledgeService(db)
    units = await service.list_units(status=status, department=department, limit=limit)
    return [KnowledgeUnitResponse.model_validate(u) for u in units]


@router.get("/{unit_id}", response_model=KnowledgeUnitResponse)
async def get_knowledge_unit(
    unit_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a single knowledge unit by ID."""
    service = KnowledgeService(db)
    unit = await service.get_unit(unit_id)
    if not unit:
        raise HTTPException(status_code=404, detail="Knowledge unit not found")
    return KnowledgeUnitResponse.model_validate(unit)


@router.post("/search", response_model=list[SearchResult])
async def search_knowledge(
    body: SearchRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Semantic search over PUBLISHED knowledge units.
    Returns units ranked by cosine similarity to the query.

    Example query: "how do we handle database migrations"
    """
    service = KnowledgeService(db)
    return await service.search(
        query=body.query,
        limit=body.limit,
        type_filter=body.type_filter,
    )


@router.post("/{unit_id}/approve", response_model=KnowledgeUnitResponse)
async def approve_unit(
    unit_id: UUID,
    body: ApproveRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Approve a DRAFT unit, optionally editing title/body first.
    Sets status to PUBLISHED — now visible to agents via /search.

    Schedules a debounced skill refresh — if multiple units are approved
    in quick succession, only one LLM call fires (30s after the last approval).
    """
    service = KnowledgeService(db)
    unit = await service.approve_unit(unit_id, title=body.title, body=body.body)
    if not unit:
        raise HTTPException(status_code=404, detail="Knowledge unit not found")

    # Only CONVENTION and DECISION units feed into the coding style skill
    if unit.type in ("CONVENTION", "DECISION"):
        _schedule_skill_refresh()
        logger.info(f"Skill refresh scheduled — fires in {SKILL_REFRESH_DEBOUNCE_SECONDS}s (or reset if more approvals come)")

    return KnowledgeUnitResponse.model_validate(unit)


@router.post("/{unit_id}/reject", response_model=KnowledgeUnitResponse)
async def reject_unit(
    unit_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Reject a DRAFT unit — marks it as noise, won't appear in review queue again."""
    service = KnowledgeService(db)
    unit = await service.reject_unit(unit_id)
    if not unit:
        raise HTTPException(status_code=404, detail="Knowledge unit not found")
    return KnowledgeUnitResponse.model_validate(unit)
