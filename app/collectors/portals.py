import logging
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.collectors.base import BasePortalCollector
from app.domain.schemas import CollectedJob, JobSource

logger = logging.getLogger(__name__)

DEFAULT_KEYWORDS = [
    "sistema",
    "desarrollador",
    "programador",
    "software",
    "python",
    "php",
    "soporte",
    "tecnolog",
    "informatic",
    "ciberseguridad",
    "seguridad",
    "redes",
    "datos",
    "erp",
    "base de datos",
    "backend",
    "fullstack",
    "full stack",
]

_EXACT_ACRONYMS = {"ti", "it", "erp", "php"}

_TRABAJOPOLIS_ID_RE = re.compile(r"/trabajo/(\d+)/")
_TRABAJANDO_ID_RE = re.compile(r"-(\d+)$")
_TRABAJITO_ID_RE = re.compile(r"-([A-Za-z0-9]{4})$")


def _matches_keywords(text: str, keywords: list[str]) -> bool:
    lowered = text.lower()
    for kw in keywords:
        kw_low = kw.lower()
        if kw_low in _EXACT_ACRONYMS:
            if re.search(rf"\b{re.escape(kw_low)}\b", lowered):
                return True
        elif re.search(rf"\b{re.escape(kw_low)}", lowered):
            return True
    return False


def _extract_detail_text_and_links(html: str) -> str:
    """Extract clean offer description plus embedded mailto/external apply URLs."""
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one("main, article, .job-detail, #content") or soup.body
    if container is None:
        return ""

    text = container.get_text(" ", strip=True)
    external_links: list[str] = []
    for a in container.select("a[href]"):
        href = str(a.get("href", "")).strip()
        if href.startswith("mailto:") or any(
            domain in href.lower()
            for domain in ("evaluar.com", "yondur", "docs.google.com/forms", "forms.gle")
        ):
            external_links.append(href)

    if external_links:
        text = f"{text}\nEnlaces detectados: {' '.join(dict.fromkeys(external_links))}"
    return text[:6000]


class _LinkBoardCollector(BasePortalCollector):
    """Collector for Bolivian job boards using verified public listing URLs."""

    listing_urls: tuple[str, ...]
    fetch_details: bool = True

    def collect(self, keywords: list[str] | None = None, limit: int = 10) -> list[CollectedJob]:
        terms = keywords or DEFAULT_KEYWORDS
        collected: list[CollectedJob] = []
        seen_urls: set[str] = set()

        for listing_url in self.listing_urls:
            if len(collected) >= limit:
                break
            try:
                html = self.fetch_html(listing_url)
            except Exception as exc:
                logger.warning(
                    "Portal %s falló al leer %s: %s", self.source.value, listing_url, exc
                )
                continue

            candidates = self.parse_listing_html(html, listing_url)
            relevant = [
                c
                for c in candidates
                if _matches_keywords(f"{c.title} {c.url} {c.raw_description}", terms)
            ]

            for item in relevant:
                if item.url in seen_urls:
                    continue
                seen_urls.add(item.url)
                if self.fetch_details:
                    item = self._enrich_from_detail(item)
                collected.append(item)
                if len(collected) >= limit:
                    break

        return collected

    def _enrich_from_detail(self, item: CollectedJob) -> CollectedJob:
        try:
            detail_html = self.fetch_html(item.url)
            detail_text = _extract_detail_text_and_links(detail_html)
            if detail_text:
                item.raw_description = detail_text
        except Exception as exc:
            logger.debug("No se pudo leer detalle %s: %s", item.url, exc)
        return item

    def parse_listing_html(self, html: str, page_url: str) -> list[CollectedJob]:
        raise NotImplementedError


class TrabajopolisCollector(_LinkBoardCollector):
    source = JobSource.TRABAJOPOLIS
    base_url = "https://www.trabajopolis.bo"
    listing_urls = ("https://www.trabajopolis.bo/",)
    fetch_details = False

    def parse_listing_html(self, html: str, page_url: str) -> list[CollectedJob]:
        soup = BeautifulSoup(html, "html.parser")
        results: list[CollectedJob] = []
        seen: set[str] = set()

        for link in soup.select("a[href*='/trabajo/']"):
            href = str(link.get("href", "")).strip()
            title = link.get_text(" ", strip=True)
            if not title or len(title) < 4:
                continue

            job_url = urljoin(page_url, href)
            if job_url in seen:
                continue
            seen.add(job_url)

            id_match = _TRABAJOPOLIS_ID_RE.search(urlparse(job_url).path)
            external_id = id_match.group(1) if id_match else None
            card = link.find_parent(["article", "div", "li"])
            snippet = card.get_text(" ", strip=True) if card else title

            results.append(
                CollectedJob(
                    source=self.source,
                    external_job_id=external_id,
                    url=job_url,
                    company="Por confirmar en Trabajópolis",
                    title=title[:200],
                    location="Bolivia",
                    raw_description=snippet,
                )
            )
        return results


class TrabajitoCollector(_LinkBoardCollector):
    source = JobSource.TRABAJITO
    base_url = "https://www.trabajito.com.bo"
    listing_urls = (
        "https://www.trabajito.com.bo/empleos/la-paz",
        "https://www.trabajito.com.bo/empleos/remoto",
        "https://www.trabajito.com.bo/empleos/bolivia",
    )
    fetch_details = True

    def parse_listing_html(self, html: str, page_url: str) -> list[CollectedJob]:
        soup = BeautifulSoup(html, "html.parser")
        results: list[CollectedJob] = []
        seen: set[str] = set()

        for link in soup.select(".job-card-title a[href*='/trabajo/'], a[href*='/trabajo/']"):
            href = str(link.get("href", "")).strip()
            path_parts = [p for p in urlparse(href).path.split("/") if p]
            if len(path_parts) < 3:
                continue

            title = link.get_text(" ", strip=True)
            if not title or len(title) < 4:
                continue

            job_url = urljoin(page_url, href)
            if job_url in seen:
                continue
            seen.add(job_url)

            id_match = _TRABAJITO_ID_RE.search(path_parts[-1])
            external_id = id_match.group(1) if id_match else None
            card = link.find_parent(["article", "div"])
            snippet = card.get_text(" ", strip=True) if card else title
            company_el = card.select_one(".job-card-company, .company") if card else None
            company = company_el.get_text(" ", strip=True) if company_el else "Empresa en Trabajito"
            location = path_parts[1].replace("-", " ").title()

            results.append(
                CollectedJob(
                    source=self.source,
                    external_job_id=external_id,
                    url=job_url,
                    company=company[:180],
                    title=title[:200],
                    location=location[:120],
                    raw_description=snippet,
                )
            )
        return results


class TrabajandoBoCollector(_LinkBoardCollector):
    source = JobSource.TRABAJANDO_BO
    base_url = "https://trabajando.com.bo"
    listing_urls = (
        "https://trabajando.com.bo/trabajo/remoto",
        "https://trabajando.com.bo/trabajo",
    )
    fetch_details = True

    def parse_listing_html(self, html: str, page_url: str) -> list[CollectedJob]:
        soup = BeautifulSoup(html, "html.parser")
        results: list[CollectedJob] = []
        seen: set[str] = set()

        for link in soup.select("a[href*='/trabajo/']"):
            href = str(link.get("href", "")).strip()
            if "?" in href:
                continue
            path_parts = [p for p in urlparse(href).path.split("/") if p]
            if len(path_parts) < 4:
                continue

            title = link.get_text(" ", strip=True)
            if not title or len(title) < 4:
                continue

            job_url = urljoin(page_url, href)
            if job_url in seen:
                continue
            seen.add(job_url)

            id_match = _TRABAJANDO_ID_RE.search(path_parts[-1])
            external_id = id_match.group(1) if id_match else None
            card = link.find_parent(["article", "div", "li"])
            snippet = card.get_text(" ", strip=True) if card else title
            location = path_parts[1].replace("-", " ").title()

            results.append(
                CollectedJob(
                    source=self.source,
                    external_job_id=external_id,
                    url=job_url,
                    company="Empresa en Trabajando.com.bo",
                    title=title[:200],
                    location=location[:120],
                    raw_description=snippet,
                )
            )
        return results


def collect_all_portals(
    keywords: list[str] | None = None,
    limit_per_portal: int = 5,
) -> list[CollectedJob]:
    """Run all configured Bolivian portal collectors without raising on individual failures."""
    collectors: list[BasePortalCollector] = [
        TrabajopolisCollector(),
        TrabajitoCollector(),
        TrabajandoBoCollector(),
    ]
    all_jobs: list[CollectedJob] = []
    for collector in collectors:
        all_jobs.extend(collector.collect(keywords=keywords, limit=limit_per_portal))
    return all_jobs
