import logging
from abc import ABC, abstractmethod

import httpx

from app.domain.schemas import CollectedJob, JobSource

logger = logging.getLogger(__name__)

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-BO,es;q=0.9,en;q=0.8",
}


class BasePortalCollector(ABC):
    """Base HTTP collector for Bolivian job boards."""

    source: JobSource
    base_url: str

    def fetch_html(self, url: str) -> str:
        with httpx.Client(headers=_DEFAULT_HEADERS, timeout=15.0, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            return response.text

    @abstractmethod
    def collect(self, keywords: list[str] | None = None, limit: int = 10) -> list[CollectedJob]:
        """Fetch and normalize job listings from the portal."""
