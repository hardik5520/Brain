"""
LangGraph extraction pipeline.

Graph shape:
    START → classify → (extractable?) → extract → END
                     → (not extractable) → END

Each node is a pure async function that receives the current state and
returns a partial state update. LangGraph merges the updates automatically.
"""

import json
import re
import logging
from typing import TypedDict, Literal

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import SystemMessage, HumanMessage
from langgraph.graph import StateGraph, END

from app.config import settings
from app.core.extraction.prompts import (
    CLASSIFY_SYSTEM, CLASSIFY_PROMPT,
    EXTRACT_SYSTEM, EXTRACT_PROMPT,
)

logger = logging.getLogger(__name__)

# ── State ─────────────────────────────────────────────────────────────────────

class ExtractionState(TypedDict):
    """The state object passed between nodes in the graph."""

    # Inputs — set before the graph runs
    pr_title: str
    pr_description: str
    pr_diff: str            # Raw diff text (we truncate to 8k chars to save tokens)
    review_comments: str    # All review comments joined as text
    source_url: str         # Link back to the original PR

    # Set by the classify node
    is_extractable: bool
    classify_reason: str

    # Set by the extract node (None if not extractable)
    extracted: dict | None

    # Set if anything goes wrong
    error: str | None


# ── LLM ──────────────────────────────────────────────────────────────────────

def _get_llm() -> ChatAnthropic:
    """Create a fresh LLM client. Haiku is cheap and fast for classify + extract."""
    return ChatAnthropic(
        model=settings.extraction_model,
        temperature=0,          # We want deterministic structured output
        api_key=settings.anthropic_api_key,
        max_tokens=1024,
    )


def _parse_json(text: str) -> dict:
    """
    Robustly parse JSON from LLM output.

    Claude (unlike GPT) sometimes:
      - Returns a JSON array [{}] instead of an object {} — we unwrap the first element
      - Returns valid JSON followed by explanation text — "Extra data" error
      - Wraps JSON in ```json ... ``` markdown fences

    This handles all of the above.
    """
    # Strip markdown code fences if present
    text = re.sub(r"```(?:json)?\s*", "", text).strip()
    text = re.sub(r"```\s*$", "", text).strip()

    # Try direct parse first
    try:
        result = json.loads(text)
        # Claude sometimes returns a list with one item instead of a plain dict
        if isinstance(result, list) and len(result) > 0:
            return result[0]
        return result
    except json.JSONDecodeError:
        pass

    # Find the first {...} block — handles trailing explanation text after the JSON
    match = re.search(r"\{.*?\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    # Broader match — greedy, catches nested objects
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    # Last resort — find array and unwrap
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        try:
            result = json.loads(match.group())
            if isinstance(result, list) and len(result) > 0:
                return result[0]
        except json.JSONDecodeError:
            pass

    raise ValueError(f"No valid JSON found in LLM response: {text[:200]}")


# ── Nodes ─────────────────────────────────────────────────────────────────────

async def classify_node(state: ExtractionState) -> dict:
    """
    Node 1: Classify whether this PR contains extractable knowledge.
    Fast and cheap — uses gpt-4o-mini by default.
    Returns early with is_extractable=False for noise PRs.
    """
    llm = _get_llm()

    prompt = CLASSIFY_PROMPT.format(
        title=state["pr_title"],
        description=state["pr_description"] or "(no description)",
        review_comments=state["review_comments"] or "(no review comments)",
    )

    try:
        response = await llm.ainvoke([
            SystemMessage(content=CLASSIFY_SYSTEM),
            HumanMessage(content=prompt),
        ])

        result = _parse_json(response.content)
        logger.info(f"Classified PR '{state['pr_title']}': {result}")

        return {
            "is_extractable": result.get("extractable", False),
            "classify_reason": result.get("reason", ""),
            "error": None,
        }

    except (json.JSONDecodeError, Exception) as e:
        logger.error(f"Classification failed for PR '{state['pr_title']}': {e}")
        return {
            "is_extractable": False,
            "classify_reason": "classification error",
            "error": str(e),
        }


async def extract_node(state: ExtractionState) -> dict:
    """
    Node 2: Extract structured knowledge from a PR we've confirmed is worth capturing.
    Only runs when classify_node returned is_extractable=True.

    Truncates the diff to 8000 chars — diffs can be huge and we care about
    the review discussion more than every line changed.
    """
    llm = _get_llm()

    # Truncate diff to avoid blowing up the context window
    diff_truncated = state["pr_diff"][:8000]
    if len(state["pr_diff"]) > 8000:
        diff_truncated += "\n\n... (diff truncated)"

    prompt = EXTRACT_PROMPT.format(
        title=state["pr_title"],
        description=state["pr_description"] or "(no description)",
        diff=diff_truncated,
        review_comments=state["review_comments"] or "(no review comments)",
    )

    try:
        response = await llm.ainvoke([
            SystemMessage(content=EXTRACT_SYSTEM),
            HumanMessage(content=prompt),
        ])

        extracted = _parse_json(response.content)
        logger.info(f"Extracted knowledge: '{extracted.get('title')}'")

        return {"extracted": extracted, "error": None}

    except (json.JSONDecodeError, Exception) as e:
        logger.error(f"Extraction failed for PR '{state['pr_title']}': {e}")
        return {"extracted": None, "error": str(e)}


# ── Routing ───────────────────────────────────────────────────────────────────

def should_extract(state: ExtractionState) -> Literal["extract", "__end__"]:
    """
    Router: after classification, decide whether to run extraction or stop.
    LangGraph calls this function and uses the return value to pick the next node.
    """
    if state.get("is_extractable") and not state.get("error"):
        return "extract"
    return "__end__"


# ── Graph Assembly ────────────────────────────────────────────────────────────

def build_extraction_graph() -> StateGraph:
    """
    Assembles and compiles the LangGraph extraction pipeline.
    Call this once at startup, reuse the compiled graph for every PR.
    """
    graph = StateGraph(ExtractionState)

    # Register nodes
    graph.add_node("classify", classify_node)
    graph.add_node("extract", extract_node)

    # Wiring
    graph.set_entry_point("classify")
    graph.add_conditional_edges("classify", should_extract)  # branches to extract or END
    graph.add_edge("extract", END)

    return graph.compile()


# Compiled graph — module-level singleton, built once on import
extraction_graph = build_extraction_graph()
