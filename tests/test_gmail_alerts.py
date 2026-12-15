from app.collectors.gmail_alerts import parse_linkedin_alert_html
from app.domain.schemas import ApplicationChannel, JobSource


def test_parse_linkedin_alert_html_extracts_unique_jobs() -> None:
    sample_html = """
    <html><body>
      <div>
        <a href="https://www.linkedin.com/comm/jobs/view/4123456789/?trackingId=abc">
          Desarrollador Backend Python
        </a>
        <div>Financiera Bolivia</div>
        <div>La Paz, Bolivia</div>
      </div>
      <div>
        <a href="https://www.linkedin.com/jobs/view/4123456789/">Ver empleo</a>
      </div>
      <div>
        <a href="https://www.linkedin.com/comm/jobs/view/4987654321/?trk=eml">
          Especialista Soporte TI
        </a>
        <div>Empresa Andina</div>
        <div>El Alto, Bolivia</div>
      </div>
    </body></html>
    """
    jobs = parse_linkedin_alert_html(sample_html, email_subject="Nuevos empleos en Bolivia")

    assert len(jobs) == 2
    assert jobs[0].source == JobSource.GMAIL_LINKEDIN
    assert jobs[0].external_job_id == "4123456789"
    assert jobs[0].url == "https://www.linkedin.com/jobs/view/4123456789"
    assert jobs[0].application_channel == ApplicationChannel.PORTAL_INTERNAL
    assert jobs[1].external_job_id == "4987654321"
