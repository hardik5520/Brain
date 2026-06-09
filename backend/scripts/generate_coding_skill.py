"""
Generate the coding style skill from approved knowledge units.

Pulls all PUBLISHED CONVENTION and DECISION units from the DB,
synthesizes them into a coding style guide, and writes:
    skills/coding_style.skill.md

This file is served by the MCP server and loaded by agents before
reviewing PRs — so it reflects *your* team's actual conventions.

Usage:
    cd backend
    uv run python scripts/generate_coding_skill.py

Run this after approving units in the dashboard, or it runs automatically
after every ingest (ingest_github.py calls this at the end).
"""

import asyncio
import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import AsyncSessionLocal
from app.core.skill_compiler import SkillCompiler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


async def run():
    async with AsyncSessionLocal() as db:
        compiler = SkillCompiler()
        output_path = await compiler.generate_coding_style_skill(db)

    print("\n" + "=" * 50)
    print("Coding style skill generated!")
    print(f"File: {output_path}")
    print("=" * 50)
    print("\nFirst 500 chars:")
    print("-" * 40)
    print(output_path.read_text()[:500])
    print("...")


if __name__ == "__main__":
    asyncio.run(run())
