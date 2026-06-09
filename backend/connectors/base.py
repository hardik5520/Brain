"""
Base connector interface.

Every data source (GitHub, Notion, Slack, etc.) implements this interface.
The rest of the system only talks to RawChunk objects — it doesn't care
where the data came from.

To add a new source:
  1. Create connectors/your_source.py
  2. Subclass BaseConnector
  3. Implement fetch_chunks()
  4. That's it — the extraction pipeline works unchanged.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class RawChunk:
    """
    Normalized unit of content from any source.
    Think of this as the lingua franca between connectors and the extraction pipeline.
    """
    text: str               # The actual content to extract knowledge from
    source_type: str        # "github_pr" | "notion" | "slack" | etc.
    source_url: str         # Direct link back to the original (for provenance)
    author: str             # Who created this content
    created_at: datetime

    # Source-specific extras (e.g. PR number, channel name, page title)
    metadata: dict = field(default_factory=dict)


class BaseConnector(ABC):
    """
    Abstract base for all data source connectors.

    Usage:
        connector = GitHubPRConnector(repo="owner/name", token="ghp_...")
        chunks = await connector.fetch_chunks()
        # pass chunks to the extraction pipeline
    """

    @abstractmethod
    async def fetch_chunks(self) -> list[RawChunk]:
        """
        Fetch content from the source and return it as normalized chunks.
        Each chunk will be independently classified and potentially extracted.
        """
        raise NotImplementedError
