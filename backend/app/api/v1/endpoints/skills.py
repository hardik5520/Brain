"""
Skills endpoints.

POST /skills/generate/coding-style — scan codebase, generate coding_style.skill.md
GET  /skills/                       — list all generated skill files
GET  /skills/{name}                 — return the content of a specific skill file
"""

import asyncio
from pathlib import Path

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

from app.core.skill_compiler import SkillCompiler, SKILLS_DIR

router = APIRouter()

# Track background generation status
_generation_status: dict[str, str] = {}  # skill_name → "running" | "done" | "error"


class SkillInfo(BaseModel):
    name: str
    size_chars: int
    path: str


class GenerateResponse(BaseModel):
    message: str
    skill_name: str


async def _run_generation(skill_name: str, project_root: Path):
    """Background task — runs skill generation without blocking the API."""
    _generation_status[skill_name] = "running"
    try:
        compiler = SkillCompiler()
        await compiler.generate_coding_style_skill(project_root)
        _generation_status[skill_name] = "done"
    except Exception as e:
        _generation_status[skill_name] = f"error: {e}"


@router.post("/generate/coding-style", response_model=GenerateResponse)
async def generate_coding_style(background_tasks: BackgroundTasks):
    """
    Trigger coding style skill generation in the background.
    Scans the codebase and writes skills/coding_style.skill.md.
    Poll GET /skills/coding_style.skill.md to see the result when done.
    """
    project_root = Path(__file__).parent.parent.parent.parent.parent

    # Run in background so the endpoint returns immediately
    background_tasks.add_task(_run_generation, "coding_style", project_root)
    _generation_status["coding_style"] = "running"

    return GenerateResponse(
        message="Skill generation started in background. Check GET /api/v1/skills/ to see when it's ready.",
        skill_name="coding_style.skill.md",
    )


@router.get("/", response_model=list[SkillInfo])
async def list_skills():
    """List all generated skill files in the skills/ directory."""
    if not SKILLS_DIR.exists():
        return []

    skills = []
    for skill_file in sorted(SKILLS_DIR.glob("*.skill.md")):
        content = skill_file.read_text(encoding="utf-8")
        skills.append(SkillInfo(
            name=skill_file.name,
            size_chars=len(content),
            path=str(skill_file),
        ))
    return skills


@router.get("/{skill_name}")
async def get_skill(skill_name: str):
    """
    Return the full content of a skill file.
    This is what an MCP server will call — returns the raw SKILL.md content.
    """
    skill_path = SKILLS_DIR / skill_name
    if not skill_path.exists():
        status = _generation_status.get(skill_name.replace(".skill.md", ""))
        if status == "running":
            raise HTTPException(status_code=202, detail="Skill is still being generated, try again shortly.")
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found.")

    return {"name": skill_name, "content": skill_path.read_text(encoding="utf-8")}
