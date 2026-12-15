import logging
from urllib.parse import quote_plus, urljoin

from bs4 import BeautifulSoup

from app.collectors.base import BasePortalCollector
from app.domain.schemas import CollectedJob, JobSource

logger = logging.getLogger(__name__)

DEFAULT_KEYWORDS = ["sistemas", "desarrollador", "python", "php", "soporte", "ciberseguridad"]


class _GenericCardPortalCollector(BasePortalCollector):
    """Resilient HTML card collector parameterized per Bolivian job board."""

    search_path_template: str
    card_selectors: tuple[str, ...]

    def collect(self, keywords: list[str] | None = None, limit: int = 10) -> list[CollectedJob]:
        terms = keywords or ["sistemas", "desarrollador"]
        collected: list[CollectedJob] = []
        seen_urls: set[str] = set()

        for term in terms:
            if len(collected) >= limit:
                break
            search_url = self.search_path_template.format(query=quote_plus(term))
            try:
                html = self.fetch_html(search_url)
            except Exception as exc:
                logger.warning("Portal %s fetch failed for '%s': %s", self.source.value, term, exc)
                continue

            for item in self.parse_listing_html(html, search_url):
                if item.url in seen_urls:
                    continue
                seen_urls.add(item.url)
                collected.append(item)
                if len(collected) >= limit:
                    break

        return collected

    def parse_listing_html(self, html: str, page_url: str) -> list[CollectedJob]:
        soup = BeautifulSoup(html, "html.parser")
        cards = []
        for selector in self.card_selectors:
            cards = soup.select(selector)
            if cards:
                break

        results: list[CollectedJob] = []
        for card in cards:
            link_tag = card.select_one("a[href]")
            if not link_tag:
                continue
            href = str(link_tag.get("href", "")).strip()
            if not href or href.startswith("#"):
                continue

            job_url = urljoin(page_url, href)
            title = link_tag.get_text(" ", strip=True) or "Oferta TI"
            company_el = card.select_one(
                ".company, .empresa, [class*='company'], [class*='empresa']"
            )
            company = (
                company_el.get_text(" ", strip=True) if company_el else "Empresa por confirmar"
            )
            loc_el = card.select_one(
                ".location, .ubicacion, [class*='location'], [class*='ciudad']"
            )
            location = loc_el.get_text(" ", strip=True) if loc_el else "Bolivia"
            snippet = card.get_text(" ", strip=True)

            results.append(
                CollectedJob(
                    source=self.source,
                    url=job_url,
                    company=company[:180],
                    title=title[:200],
                    location=location[:120],
                    raw_description=snippet,
                )
            )
        return results


class TrabajopolisCollector(_GenericCardPortalCollector):
    source = JobSource.TRABAJOPOLIS
    base_url = "https://www.trabajopolis.bo"
    search_path_template = "https://www.trabajopolis.bo/ofertas-de-trabajo/?q={query}"
    card_selectors = ("article.job-listing", ".job_listing", "article", ".listing-item")


class TrabajitoCollector(_GenericCardPortalCollector):
    source = JobSource.TRABAJITO
    base_url = "https://www.trabajito.com.bo"
    search_path_template = "https://www.trabajito.com.bo/empleos?q={query}"
    card_selectors = (".job-card", "article.job", ".oferta-item", "article")


class TrabajandoBoCollector(_GenericCardPortalCollector):
    source = JobSource.TRABAJANDO_BO
    base_url = "https://www.trabajando.com.bo"
    search_path_template = "https://www.trabajando.com.bo/trabajos?q={query}"
    card_selectors = (".offer-card", ".job-offer", "article", ".result-item")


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
