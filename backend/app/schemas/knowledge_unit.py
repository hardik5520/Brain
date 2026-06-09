"""
Pydantic schemas — define the shape of API request and response bodies.
Separate from SQLAlchemy models so we control exactly what goes in/out of the API.
"""

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ── Requests ──────────────────────────────────────────────────────────────────

class IngestGitHubRequest(BaseModel):
    """Body for POST /ingest/github — kick off ingestion from a repo."""
    repo: str = Field(
        ...,
        description="GitHub repo in owner/name format",
        examples=["langchain-ai/langchain"]
    )
    max_prs: int = Field(
        default=50,
        ge=1, le=200,
        description="How many closed PRs to pull (most recent first)"
    )
    # Which department this repo's knowledge belongs to
    department: str = Field(default="IT/Tech", description="IT/Tech | HR | Operations | Sales | General")


class SearchRequest(BaseModel):
    """Body for POST /knowledge/search — semantic search over published knowledge."""
    query: str = Field(..., description="Natural language search query")
    limit: int = Field(default=10, ge=1, le=50)
    # Optional filter: only return specific knowledge types
    type_filter: Optional[str] = Field(default=None, description="CONVENTION | DECISION | PROCESS | POLICY")


class ApproveRequest(BaseModel):
    """Body for POST /knowledge/{id}/approve — publish a DRAFT unit."""
    # Optionally override the title/body before approving
    title: Optional[str] = None
    body: Optional[str] = None


# ── Responses ─────────────────────────────────────────────────────────────────

class KnowledgeUnitResponse(BaseModel):
    """Full knowledge unit returned by the API."""
    id: uuid.UUID
    type: str
    title: str
    body: str
    confidence: float
    source_type: str
    source_url: str
    author: str
    entities: list[str]
    department: str
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}  # Allow building from SQLAlchemy model


class SearchResult(BaseModel):
    """One result from semantic search, includes similarity score."""
    unit: KnowledgeUnitResponse
    similarity: float = Field(description="Cosine similarity 0–1, higher = more relevant")


class IngestResponse(BaseModel):
    """Returned after an ingestion run completes."""
    repo: str
    prs_processed: int
    units_extracted: int    # How many KnowledgeUnits were created (DRAFT)
    units_skipped: int      # PRs classified as noise / not extractable
    errors: int             # PRs that failed due to API or LLM errors
