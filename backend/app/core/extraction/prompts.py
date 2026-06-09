"""
LLM prompts for the two-step extraction pipeline.

Step 1 — CLASSIFY: Is this PR worth extracting knowledge from?
Step 2 — EXTRACT:  Pull the actual structured knowledge out of it.

Keeping prompts in one file makes them easy to iterate on without
touching pipeline logic.
"""

# ── Step 1: Classification ────────────────────────────────────────────────────
#
# We classify before extracting because extraction is expensive (GPT-4o call
# with a large prompt). Most PRs are noise — bug fixes, dependency bumps,
# typo corrections. We only want to extract from PRs that reveal something
# about *how the team works*.

CLASSIFY_SYSTEM = """You are analyzing GitHub pull requests to find reusable company knowledge.

You are looking for PRs that reveal ANY of the following — be generous:
- Code conventions or patterns the team follows ("we use X style", "we always do Y")
- Architectural or technical decisions ("we chose X because...", "we changed approach because...")
- Engineering processes or workflows ("how we test", "how we release", "how we review")
- Team policies or rules ("all PRs need X", "we don't support Y")
- Bug fixes that reveal a non-obvious constraint or lesson ("never do X because it causes Y")
- Security or performance considerations worth remembering
- Changes that explain WHY something works a certain way

When in doubt, lean towards extractable = true.
It is better to extract a borderline unit and let a human reject it
than to silently miss real company knowledge.

Only return extractable = false for:
- Pure documentation typo fixes
- Pure dependency version bumps
- Automated bot PRs

Return valid JSON only."""

CLASSIFY_PROMPT = """Analyze this GitHub pull request.

PR Title: {title}
PR Description: {description}

Review Comments:
{review_comments}

Does this PR contain knowledge worth capturing for future engineers or AI agents?

Return JSON:
{{
  "extractable": true or false,
  "reason": "one sentence explaining your decision"
}}"""


# ── Step 2: Extraction ────────────────────────────────────────────────────────
#
# Only runs if classification returned extractable=true.
# We give the LLM the full diff here so it can ground the knowledge
# in specific code locations.

EXTRACT_SYSTEM = """You are extracting structured company knowledge from a GitHub pull request.

Your output will be stored in a knowledge base and served to AI agents and new engineers.
Write clearly, concisely, and in a way that would make sense to someone who hasn't seen this PR.

Knowledge types:
- CONVENTION: a recurring pattern or style rule the team follows
- DECISION:   a one-time architectural or technical choice with a rationale
- PROCESS:    a repeatable workflow (deployment, incident response, onboarding)
- POLICY:     a team rule or constraint (review requirements, test coverage, etc.)

IMPORTANT: Return a single JSON object only. No explanation text before or after. No arrays. Just the object."""

EXTRACT_PROMPT = """Extract the company knowledge from this GitHub pull request.

PR Title: {title}
PR Description: {description}

Diff (may be truncated):
{diff}

Review Comments:
{review_comments}

Return JSON:
{{
  "title": "short descriptive title for this knowledge (max 80 chars)",
  "type": "CONVENTION | DECISION | PROCESS | POLICY",
  "body": "detailed markdown explanation — include context, rationale, and any edge cases mentioned",
  "entities": ["tag1", "tag2"],
  "confidence": 0.0 to 1.0
}}

For confidence:
- 0.9+ : crystal clear, explicitly stated in the PR
- 0.7-0.9: clearly implied but not spelled out
- 0.5-0.7: reasonable inference, some ambiguity
- below 0.5: don't extract — return the classify step as false instead"""
