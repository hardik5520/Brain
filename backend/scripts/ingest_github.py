"""
Manual ingestion script — run this from the command line to kick off a GitHub ingest.

Usage:
    python scripts/ingest_github.py --repo langchain-ai/langchain --max-prs 30

This does the same thing as POST /api/v1/knowledge/ingest/github but runs
directly without needing the API server up. Good for testing the pipeline.
"""

import asyncio
import argparse
import logging
import sys
import os

# Allow imports from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings
from app.core.database import AsyncSessionLocal
from app.services.knowledge_service import KnowledgeService
from app.core.skill_compiler import SkillCompiler
from connectors.github.pr_connector import GitHubPRConnector

# Note: skill generation runs AFTER ingest, using whatever units are already PUBLISHED.
# New units from this ingest start as DRAFT — they won't appear in the skill until approved.

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


async def run(repo: str, max_prs: int):
    logger.info(f"Starting ingestion: {repo} (max {max_prs} PRs)")

    connector = GitHubPRConnector(
        repo=repo,
        token=settings.github_token,
        max_prs=max_prs,
    )

    logger.info("Fetching PRs from GitHub...")
    chunks = await connector.fetch_chunks()
    logger.info(f"Got {len(chunks)} chunks to process")

    extracted = skipped = errors = 0

    async with AsyncSessionLocal() as db:
        service = KnowledgeService(db)

        for i, chunk in enumerate(chunks, 1):
            pr_num = chunk.metadata.get("pr_number", "?")
            logger.info(f"[{i}/{len(chunks)}] Processing PR #{pr_num}: {chunk.metadata.get('title', '')[:60]}")

            try:
                unit = await service.process_chunk(chunk)
                if unit:
                    extracted += 1
                    logger.info(f"  ✓ Extracted: '{unit.title}' (confidence={unit.confidence:.2f})")
                else:
                    skipped += 1
                    logger.info(f"  — Skipped (no extractable knowledge)")
            except Exception as e:
                errors += 1
                logger.error(f"  ✗ Error on PR #{pr_num}: {type(e).__name__}: {e}")

    # Auto-regenerate coding style skill after every ingest
    # Pulls approved CONVENTION + DECISION units from DB → synthesizes into skill file
    # Only runs if something was extracted (no point regenerating if nothing changed)
    if extracted > 0:
        logger.info("Regenerating coding_style.skill.md from approved knowledge units...")
        try:
            async with AsyncSessionLocal() as skill_db:
                skill_path = await SkillCompiler().generate_coding_style_skill(skill_db)
            logger.info(f"  ✓ Skill updated: {skill_path}")
        except Exception as e:
            logger.warning(f"  ⚠ Skill generation failed (non-fatal): {e}")

    # Summary
    print("\n" + "="*50)
    print(f"Ingestion complete for {repo}")
    print(f"  PRs processed : {len(chunks)}")
    print(f"  Units extracted (DRAFT): {extracted}")
    print(f"  Skipped (noise): {skipped}")
    print(f"  Errors: {errors}")
    print("="*50)
    print(f"\nReview drafts at: GET http://localhost:8000/api/v1/knowledge?status=DRAFT")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest GitHub PRs into Company Brain")
    parser.add_argument("--repo", required=True, help="GitHub repo: owner/name")
    parser.add_argument("--max-prs", type=int, default=50, help="Max PRs to process")
    args = parser.parse_args()

    asyncio.run(run(args.repo, args.max_prs))
