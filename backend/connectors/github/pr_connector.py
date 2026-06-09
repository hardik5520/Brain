"""
GitHub PR Connector.

Fetches closed/merged pull requests from a GitHub repository along with
their review comments. Each PR becomes one RawChunk fed into the extraction pipeline.

Reuses the pattern from the pr-reviewer-distillation scrape_prs.py but outputs
RawChunk objects instead of training traces.

Rate limits:
  - Unauthenticated: 60 requests/hour  → set GITHUB_TOKEN
  - Authenticated:   5000 requests/hour → plenty for v0
"""

import logging
from datetime import datetime, timezone

import httpx

from connectors.base import BaseConnector, RawChunk

logger = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"


class GitHubPRConnector(BaseConnector):
    """
    Pulls closed PRs from a GitHub repo and formats them as RawChunks.

    Each chunk contains:
      - PR title + description
      - The diff (first 10k chars — diffs can be huge)
      - All review comments joined as readable text

    Example:
        connector = GitHubPRConnector(repo="langchain-ai/langchain", token="ghp_...")
        chunks = await connector.fetch_chunks()
    """

    def __init__(self, repo: str, token: str = "", max_prs: int = 50):
        """
        Args:
            repo:    GitHub repo in "owner/name" format
            token:   Personal access token (optional but recommended)
            max_prs: Maximum number of closed PRs to fetch
        """
        self.repo = repo
        self.max_prs = max_prs
        self.headers = {
            "Accept": "application/vnd.github.v3+json",
            **({"Authorization": f"token {token}"} if token else {}),
        }

    async def fetch_chunks(self) -> list[RawChunk]:
        """Fetch PRs and their reviews, return as RawChunks."""
        async with httpx.AsyncClient(headers=self.headers, timeout=30) as client:
            prs = await self._fetch_prs(client)
            logger.info(f"Fetched {len(prs)} closed PRs from {self.repo}")

            chunks = []
            for pr in prs:
                try:
                    chunk = await self._pr_to_chunk(client, pr)
                    chunks.append(chunk)
                except Exception as e:
                    logger.warning(f"Skipping PR #{pr['number']}: {e}")

            logger.info(f"Built {len(chunks)} chunks from {self.repo}")
            return chunks

    # PR title prefixes that are pure noise — skip without even calling the LLM
    NOISE_PREFIXES = (
        "chore(deps)",
        "chore(deps-dev)",
        "bump ",
        "ci:",
        "chore: bump",
        "chore: release",
        "release:",
    )

    # PR title substrings that indicate translation PRs — no engineering knowledge
    NOISE_SUBSTRINGS = (
        " translation for ",
        " translation for`",
        "add translation",
        "update translation",
        "update translations",
        "translations for ",
    )

    # Translation emoji prefix used by fastapi and many OSS repos
    NOISE_EMOJI_PREFIXES = ("🌐",)

    # Bot accounts that only create automated PRs — never have useful knowledge
    NOISE_AUTHORS = {"dependabot[bot]", "renovate[bot]", "renovate-bot", "github-actions[bot]"}

    async def _fetch_prs(self, client: httpx.AsyncClient) -> list[dict]:
        """
        Fetch closed merged PRs with the most review comments — highest signal first.

        Strategy: use the GitHub Issues API (which includes PRs) sorted by most commented.
        PRs with lots of discussion are far more likely to contain extractable knowledge
        than recent PRs which are often just docs fixes or minor patches.
        """
        seen_ids = set()
        candidates = []
        page = 1

        # Fetch a large pool, filter, then take top max_prs by comment count
        while len(candidates) < self.max_prs * 6 and page <= 8:
            # Issues API lets us sort by comments — pulls API doesn't
            response = await client.get(
                f"{GITHUB_API}/repos/{self.repo}/issues",
                params={
                    "state": "closed",
                    "sort": "comments",       # most discussed first
                    "direction": "desc",
                    "per_page": 100,
                    "page": page,
                },
            )
            response.raise_for_status()
            batch = response.json()

            if not batch:
                break

            for issue in batch:
                # Issues API returns both issues and PRs — skip plain issues
                if "pull_request" not in issue:
                    continue

                pr_id = issue["number"]

                if pr_id in seen_ids:
                    continue
                seen_ids.add(pr_id)

                # Skip bot authors
                author = issue["user"]["login"]
                if author in self.NOISE_AUTHORS:
                    continue

                # Skip noise titles
                title = issue["title"]
                title_lower = title.lower()
                if any(title_lower.startswith(prefix) for prefix in self.NOISE_PREFIXES):
                    continue
                if any(title.startswith(prefix) for prefix in self.NOISE_EMOJI_PREFIXES):
                    continue
                if any(substring in title_lower for substring in self.NOISE_SUBSTRINGS):
                    continue

                # Must have at least 1 comment — silent PRs rarely have knowledge
                if issue.get("comments", 0) < 1:
                    continue

                candidates.append(issue)

            page += 1

        # Now fetch full PR details (issues API doesn't include merged_at)
        prs = []
        for issue in candidates[:self.max_prs * 2]:
            try:
                response = await client.get(
                    f"{GITHUB_API}/repos/{self.repo}/pulls/{issue['number']}"
                )
                response.raise_for_status()
                pr = response.json()

                # Only merged PRs
                if pr.get("merged_at"):
                    prs.append(pr)
                    if len(prs) >= self.max_prs:
                        break
            except Exception as e:
                logger.warning(f"Could not fetch PR #{issue['number']}: {e}")

        logger.info(f"Selected {len(prs)} high-discussion merged PRs from {self.repo}")
        return prs

    async def _pr_to_chunk(self, client: httpx.AsyncClient, pr: dict) -> RawChunk:
        """
        Convert a single PR dict (from GitHub API) into a RawChunk.
        Fetches the diff and review comments separately.
        """
        pr_number = pr["number"]
        pr_url = pr["html_url"]

        # Fetch the raw diff
        diff_text = await self._fetch_diff(client, pr_number)

        # Fetch review comments
        comments = await self._fetch_review_comments(client, pr_number)
        comments_text = self._format_comments(comments)

        # Build the full text that the LLM will analyze
        full_text = f"""PR Title: {pr['title']}

PR Description:
{pr.get('body') or '(no description)'}

Review Comments:
{comments_text or '(no review comments)'}

Diff (truncated to 10k chars):
{diff_text[:10_000]}"""

        return RawChunk(
            text=full_text,
            source_type="github_pr",
            source_url=pr_url,
            author=pr["user"]["login"],
            created_at=datetime.fromisoformat(pr["merged_at"].replace("Z", "+00:00")),
            metadata={
                "pr_number": pr_number,
                "repo": self.repo,
                "title": pr["title"],
                "description": pr.get("body", ""),
                "diff": diff_text,
                "review_comments": comments_text,
                "additions": pr.get("additions", 0),
                "deletions": pr.get("deletions", 0),
            },
        )

    async def _fetch_diff(self, client: httpx.AsyncClient, pr_number: int) -> str:
        """Fetch the raw diff for a PR."""
        response = await client.get(
            f"{GITHUB_API}/repos/{self.repo}/pulls/{pr_number}",
            headers={**self.headers, "Accept": "application/vnd.github.v3.diff"},
        )
        response.raise_for_status()
        return response.text

    async def _fetch_review_comments(self, client: httpx.AsyncClient, pr_number: int) -> list[dict]:
        """Fetch all review comments (inline code comments) for a PR."""
        response = await client.get(
            f"{GITHUB_API}/repos/{self.repo}/pulls/{pr_number}/comments",
            params={"per_page": 100},
        )
        response.raise_for_status()
        return response.json()

    def _format_comments(self, comments: list[dict]) -> str:
        """Join review comments into readable text for the LLM."""
        if not comments:
            return ""

        lines = []
        for c in comments:
            author = c["user"]["login"]
            body = c["body"].strip()
            path = c.get("path", "")
            # Format: "@author on path/to/file: comment text"
            lines.append(f"@{author} on {path}:\n  {body}")

        return "\n\n".join(lines)
