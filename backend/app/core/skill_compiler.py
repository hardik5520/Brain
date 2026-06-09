"""
Skill Compiler — generates SKILL.md files from approved knowledge units.

A SKILL.md file is a structured markdown file that AI agents load
to understand how to behave in a specific context. Format:

    ---
    name: skill-name
    description: what this skill does
    version: 1
    generated_at: 2026-01-01
    ---

    # Instructions
    ... markdown content the agent follows ...

How it works:
  - Pulls all PUBLISHED CONVENTION and DECISION units from the DB
  - These were extracted from the company's own PRs (real conventions)
  - Asks Claude to synthesize them into a structured coding style guide
  - The result is what a PR reviewer agent follows when reviewing new PRs

This means the skill file reflects *this company's* actual practices —
not generic advice, not another project's standards.
"""

import logging
from datetime import date
from pathlib import Path

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import SystemMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.knowledge_unit import KnowledgeUnit

logger = logging.getLogger(__name__)

# Where generated skill files are saved — project root /skills/
SKILLS_DIR = Path(__file__).parent.parent.parent.parent / "skills"


CODING_STYLE_SYSTEM = """You are synthesizing a company's engineering knowledge into a coding style guide.

You will receive a list of CONVENTIONS and DECISIONS extracted from the company's own pull requests.
These are real patterns the team follows — not generic advice.

Your output will be saved as a SKILL.md file that a PR reviewer AI agent will load
before reviewing pull requests. The agent will follow your instructions when writing reviews.

Write practical, specific instructions grouped by topic (e.g. API Design, Error Handling, Testing).
Good: "Always use async def for endpoint functions — the team never uses sync def in FastAPI routes"
Bad: "Use good naming conventions"

Output format — return ONLY the markdown content, no code fences:

---
name: coding-style
description: Coding conventions and engineering decisions for this project
version: 1
generated_at: {today}
source: pr-knowledge-extraction
units_used: {unit_count}
---

# Coding Style Guide

(synthesized from {unit_count} approved knowledge units)

(your content here)
"""

CODING_STYLE_PROMPT = """Here are the approved CONVENTIONS and DECISIONS extracted from this company's pull requests:

{units_text}

Synthesize these into a practical coding style guide that a PR reviewer agent can follow.
Group related conventions together under clear headings.
Where a decision has rationale, include a brief "why" — it helps the reviewer explain things to contributors."""


class SkillCompiler:

    def __init__(self):
        self.llm = ChatAnthropic(
            model=settings.extraction_model,
            temperature=0.2,
            api_key=settings.anthropic_api_key,
            max_tokens=4096,
        )
        SKILLS_DIR.mkdir(exist_ok=True)

    async def generate_coding_style_skill(self, db: AsyncSession) -> Path:
        """
        Pull approved CONVENTION + DECISION units from the DB and synthesize
        them into skills/coding_style.skill.md.

        The DB session is passed in so this can be called from anywhere
        that already has a session (ingest script, API endpoint, etc).

        Returns the path to the generated skill file.
        """
        # Pull all published CONVENTION and DECISION units — these are the
        # ones that directly describe how the team writes code
        result = await db.execute(
            select(KnowledgeUnit)
            .where(KnowledgeUnit.status == "PUBLISHED")
            .where(KnowledgeUnit.type.in_(["CONVENTION", "DECISION"]))
            .order_by(KnowledgeUnit.confidence.desc())
        )
        units = list(result.scalars().all())

        if not units:
            logger.warning("No published CONVENTION/DECISION units found — skill file will be empty placeholder")
            return self._write_empty_skill()

        logger.info(f"Building coding_style skill from {len(units)} published units...")

        # Format each unit clearly for the LLM
        units_text = "\n\n".join(
            f"[{u.type}] {u.title}\n{u.body}\n(source: {u.source_url})"
            for u in units
        )

        prompt = CODING_STYLE_PROMPT.format(units_text=units_text)

        logger.info("Calling LLM to synthesize skill file...")
        response = await self.llm.ainvoke([
            SystemMessage(content=CODING_STYLE_SYSTEM.format(
                today=date.today(),
                unit_count=len(units),
            )),
            HumanMessage(content=prompt),
        ])

        skill_content = response.content.strip()
        output_path = SKILLS_DIR / "coding_style.skill.md"
        output_path.write_text(skill_content, encoding="utf-8")

        logger.info(f"Skill written: {output_path} ({len(units)} units used)")
        return output_path

    def _write_empty_skill(self) -> Path:
        """Write a placeholder when there are no approved units yet."""
        content = f"""---
name: coding-style
description: Coding conventions for this project (no approved units yet)
version: 1
generated_at: {date.today()}
source: pr-knowledge-extraction
units_used: 0
---

# Coding Style Guide

No approved knowledge units found yet.

To populate this skill:
1. Run `uv run python scripts/ingest_github.py --repo your-org/your-repo --max-prs 50`
2. Open the dashboard at http://localhost:3000
3. Approve the CONVENTION and DECISION units
4. Re-run `uv run python scripts/generate_coding_skill.py`
"""
        output_path = SKILLS_DIR / "coding_style.skill.md"
        output_path.write_text(content, encoding="utf-8")
        return output_path
