"""
Company Brain — MCP Server

Exposes Company Brain's knowledge to any MCP-compatible AI agent:
Claude Code, Cursor, custom LangGraph agents, PR reviewers, etc.

Tools exposed:
  search_knowledge   — semantic search over published knowledge units
  get_skill          — get a SKILL.md file by name (e.g. coding_style)
  list_skills        — list all available skill files
  list_knowledge     — list published knowledge units, optionally by department

How it works:
  This server is a thin wrapper over the FastAPI backend.
  It translates MCP tool calls → HTTP requests → formats results for agents.
  The FastAPI server must be running on API_BASE_URL.

How to connect to Claude Code:
  Add .mcp.json at project root (already done).
  Claude Code will auto-discover and connect on startup.

How to run standalone (for testing):
  cd backend
  uv run python -m mcp_server.server
"""

import json
import httpx
from mcp.server.fastmcp import FastMCP
from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────────────

# The FastAPI backend URL — MCP server calls this
API_BASE_URL = "http://localhost:8000/api/v1"

# Skills directory — where .skill.md files live
SKILLS_DIR = Path(__file__).parent.parent.parent / "skills"

# ── MCP Server ────────────────────────────────────────────────────────────────

mcp = FastMCP(
    name="Company Brain",
    instructions="""
You have access to Company Brain — a knowledge base built from this company's
GitHub pull requests, documentation, and internal processes.

Use these tools to:
- Find out how this company does things before making decisions
- Get coding conventions before writing or reviewing code
- Understand architectural decisions and why they were made
- Load skills that give you context-specific instructions

Always search the knowledge base before answering questions about company practices.
""",
)


# ── Tool 1: search_knowledge ──────────────────────────────────────────────────

@mcp.tool()
async def search_knowledge(
    query: str,
    department: str = "all",
    limit: int = 5,
) -> str:
    """
    Search Company Brain's knowledge base using natural language.

    Use this to answer questions like:
    - "how do we handle database migrations?"
    - "what is our error handling convention?"
    - "how does authentication work in this project?"

    Args:
        query:      Natural language question or topic
        department: Filter by team — "IT/Tech", "HR", "Operations", "Sales", "General", or "all"
        limit:      Max results to return (default 5)

    Returns formatted knowledge units ranked by relevance.
    """
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{API_BASE_URL}/knowledge/search",
            json={
                "query": query,
                "limit": limit,
                "type_filter": None,
            },
        )
        resp.raise_for_status()
        results = resp.json()

    if not results:
        return f"No published knowledge found for: '{query}'\n\nTip: knowledge units must be approved before they appear here."

    # Format results clearly for the agent
    lines = [f"Found {len(results)} knowledge unit(s) for: '{query}'\n"]

    for i, item in enumerate(results, 1):
        unit = item["unit"]
        similarity_pct = round(item["similarity"] * 100)

        lines.append(f"{'─' * 50}")
        lines.append(f"[{i}] {unit['type']} — {similarity_pct}% relevant")
        lines.append(f"Title: {unit['title']}")
        lines.append(f"Author: @{unit['author']}  |  Department: {unit['department']}")
        lines.append(f"")
        lines.append(unit["body"])
        lines.append(f"")
        lines.append(f"Source: {unit['source_url']}")

    return "\n".join(lines)


# ── Tool 2: get_skill ─────────────────────────────────────────────────────────

@mcp.tool()
async def get_skill(skill_name: str = "coding_style") -> str:
    """
    Get a SKILL.md file — structured instructions for a specific context.

    Available skills:
    - "coding_style"  : coding conventions for this project (auto-generated from codebase)

    Use this before:
    - Writing new code (loads coding conventions)
    - Reviewing a PR (loads code review standards)
    - Onboarding to understand how the project works

    Args:
        skill_name: Name of the skill (without .skill.md extension)

    Returns the full SKILL.md content.
    """
    # Normalize name — accept "coding_style" or "coding_style.skill.md"
    if not skill_name.endswith(".skill.md"):
        skill_name = f"{skill_name}.skill.md"

    skill_path = SKILLS_DIR / skill_name

    if not skill_path.exists():
        # Also try via API in case it's stored server-side
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{API_BASE_URL}/skills/{skill_name}")
            if resp.status_code == 200:
                data = resp.json()
                return data["content"]
            elif resp.status_code == 202:
                return f"Skill '{skill_name}' is still being generated. Try again in a moment."

        return (
            f"Skill '{skill_name}' not found.\n\n"
            f"To generate the coding style skill, run:\n"
            f"  cd backend && uv run python scripts/generate_coding_skill.py"
        )

    return skill_path.read_text(encoding="utf-8")


# ── Tool 3: list_skills ───────────────────────────────────────────────────────

@mcp.tool()
async def list_skills() -> str:
    """
    List all available SKILL.md files in Company Brain.

    Returns the name and description of each skill so you can
    decide which one to load with get_skill().
    """
    skills = []

    # Check local skills directory
    if SKILLS_DIR.exists():
        for skill_file in sorted(SKILLS_DIR.glob("*.skill.md")):
            content = skill_file.read_text(encoding="utf-8")
            # Extract description from YAML frontmatter
            description = _extract_frontmatter_field(content, "description") or "No description"
            skills.append(f"• {skill_file.stem}  —  {description}")

    if not skills:
        return (
            "No skills generated yet.\n\n"
            "Generate the coding style skill:\n"
            "  cd backend && uv run python scripts/generate_coding_skill.py"
        )

    return "Available skills:\n\n" + "\n".join(skills)


# ── Tool 4: list_knowledge ────────────────────────────────────────────────────

@mcp.tool()
async def list_knowledge(
    department: str = "IT/Tech",
    limit: int = 20,
) -> str:
    """
    List published knowledge units for a department.

    Use this to browse what Company Brain knows about a team's practices.
    For targeted lookup, use search_knowledge() instead.

    Args:
        department: "IT/Tech" | "HR" | "Operations" | "Sales" | "General"
        limit:      Max units to list
    """
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            f"{API_BASE_URL}/knowledge/",
            params={"status": "PUBLISHED", "department": department, "limit": limit},
        )
        resp.raise_for_status()
        units = resp.json()

    if not units:
        return f"No published knowledge for department: {department}"

    lines = [f"Published knowledge — {department} ({len(units)} units)\n"]
    for unit in units:
        lines.append(f"  [{unit['type']}] {unit['title']}")
        lines.append(f"           by @{unit['author']} · {unit['source_type']}")
        lines.append("")

    return "\n".join(lines)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _extract_frontmatter_field(content: str, field: str) -> str | None:
    """Extract a field from YAML frontmatter between --- markers."""
    lines = content.split("\n")
    in_frontmatter = False
    for line in lines:
        if line.strip() == "---":
            in_frontmatter = not in_frontmatter
            continue
        if in_frontmatter and line.startswith(f"{field}:"):
            return line.split(":", 1)[1].strip()
    return None


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Runs via stdio — Claude Code connects by launching this as a subprocess
    mcp.run(transport="stdio")
