"""
SQLAlchemy model for the knowledge_units table.
Mirrors the schema defined in schema.sql.
"""

import uuid
from datetime import datetime

from sqlalchemy import String, Text, Float, DateTime, func
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from pgvector.sqlalchemy import Vector

from app.core.database import Base


class KnowledgeUnit(Base):
    __tablename__ = "knowledge_units"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    # CONVENTION | DECISION | PROCESS | POLICY
    type: Mapped[str] = mapped_column(String(20), nullable=False)

    title: Mapped[str] = mapped_column(Text, nullable=False)

    # Full structured markdown explanation of the knowledge
    body: Mapped[str] = mapped_column(Text, nullable=False)

    # 0.0–1.0 LLM confidence score from extraction step
    confidence: Mapped[float] = mapped_column(Float, default=0.0)

    # Source tracking — where did this come from?
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)  # "github_pr"
    source_url: Mapped[str] = mapped_column(Text, nullable=False)         # link to PR
    raw_source: Mapped[str] = mapped_column(Text, nullable=False)         # original text

    # Who authored the original source — GitHub username, Slack name, etc.
    author: Mapped[str] = mapped_column(Text, default="unknown")

    # LLM-extracted tags, e.g. ["authentication", "postgres", "error-handling"]
    entities: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)

    # Which team this knowledge belongs to — drives the dashboard dropdown
    # IT/Tech | HR | Operations | Sales | General
    department: Mapped[str] = mapped_column(String(50), default="IT/Tech")

    # Approval workflow: agents only see PUBLISHED units
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")

    # 512-dim embedding for semantic search (Voyage AI voyage-3-lite)
    embedding: Mapped[list[float]] = mapped_column(Vector(512), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<KnowledgeUnit id={self.id} type={self.type} title='{self.title[:40]}' status={self.status}>"
