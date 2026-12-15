from app.collectors.portals import (
    TrabajandoBoCollector,
    TrabajitoCollector,
    TrabajopolisCollector,
)
from app.domain.schemas import JobSource


def test_trabajito_parses_job_cards() -> None:
    html = """
    <html><body>
      <article class="job-card">
        <h2 class="job-card-title">
          <a href="/trabajo/la-paz/desarrollador-python-andina-AB12">Desarrollador Python</a>
        </h2>
        <span class="job-card-company">Andina Tech</span>
      </article>
    </body></html>
    """
    items = TrabajitoCollector().parse_listing_html(html, "https://www.trabajito.com.bo/empleos/la-paz")
    assert len(items) == 1
    assert items[0].source == JobSource.TRABAJITO
    assert items[0].external_job_id == "AB12"
    assert items[0].company == "Andina Tech"
    assert items[0].location == "La Paz"


def test_trabajando_and_trabajopolis_parse_real_url_patterns() -> None:
    tb_html = """
    <html><body>
      <div>
        <a href="/trabajo/santa-cruz/tecnologia/tecnico-en-sistemas-74559">Técnico en Sistemas</a>
      </div>
    </body></html>
    """
    tb_items = TrabajandoBoCollector().parse_listing_html(tb_html, "https://trabajando.com.bo/trabajo")
    assert len(tb_items) == 1
    assert tb_items[0].external_job_id == "74559"
    assert tb_items[0].location == "Santa Cruz"

    tp_html = """
    <html><body>
      <div>
        <a href="/trabajo/1241623/analista-de-sistemas">Analista de Sistemas</a>
      </div>
    </body></html>
    """
    tp_items = TrabajopolisCollector().parse_listing_html(tp_html, "https://www.trabajopolis.bo/")
    assert len(tp_items) == 1
    assert tp_items[0].external_job_id == "1241623"
