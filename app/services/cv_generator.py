import re
from pathlib import Path

from bs4 import BeautifulSoup
from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from app.domain.guardrails import validate_deliverable_text
from app.domain.models import Job, JobEvaluation
from app.domain.schemas import ApplicationChannel, JobFocus, MasterProfile

_FOCUS_PROFILES: dict[str, dict[str, object]] = {
    JobFocus.FULLSTACK.value: {
        "headline": "Desarrollador Full Stack (Python / PHP) y Sistemas ERP",
        "summary": (
            "Egresado de Ingeniería de Sistemas con experiencia comprobada en desarrollo "
            "backend y modular con Python (Frappe Bench, APIs REST) y PHP (CodeIgniter), "
            "bases de datos relacionales MySQL/MariaDB y despliegue en contenedores Docker. "
            "Orientado a código limpio, automatización operativa y soluciones confiables."
        ),
        "skill_groups": [
            {
                "label": "Lenguajes y Frameworks",
                "skills": ["Python", "PHP", "CodeIgniter", "Frappe Bench"],
            },
            {
                "label": "APIs y Datos",
                "skills": ["APIs REST", "MySQL", "MariaDB", "SQL", "Automatización Excel"],
            },
            {
                "label": "Infraestructura y Soporte",
                "skills": ["Docker", "Linux", "Redes", "Soporte Técnico"],
            },
        ],
    },
    JobFocus.DATOS_BANCA.value: {
        "headline": "Desarrollador de Sistemas Financieros, Datos y Contabilidad (Python / PHP)",
        "summary": (
            "Egresado de Ingeniería de Sistemas con experiencia directa en software financiero "
            "y contable bajo normativa ASFI / Ley 393. Desarrollo de módulos de contabilidad, "
            "arqueo de caja, simuladores financieros, normalización automática de archivos Excel, "
            "reportes ERP y APIs REST sobre MySQL/MariaDB y Docker."
        ),
        "skill_groups": [
            {
                "label": "Sistemas Financieros y ERP",
                "skills": [
                    "Normativa ASFI / Ley 393",
                    "Módulos Contables",
                    "Arqueo de Caja",
                    "Simuladores Financieros",
                    "Frappe Bench",
                ],
            },
            {
                "label": "Backend y Bases de Datos",
                "skills": ["Python", "PHP", "CodeIgniter", "MySQL", "MariaDB", "APIs REST"],
            },
            {
                "label": "Automatización y Despliegue",
                "skills": [
                    "Normalizador de Excel",
                    "Automatización de Contratos",
                    "Reportes",
                    "Docker",
                ],
            },
        ],
    },
    JobFocus.SEGURIDAD_OWASP.value: {
        "headline": "Desarrollador de Sistemas con Enfoque en Ciberseguridad y Redes",
        "summary": (
            "Egresado de Ingeniería de Sistemas con formación certificada en Hacker Ético e "
            "Introducción a la Ciberseguridad (Cisco Networking Academy) y experiencia práctica "
            "en desarrollo de sistemas financieros/ERP (Python, PHP CodeIgniter), validación de "
            "datos, administración de redes, soporte técnico y operación en contenedores Docker."
        ),
        "skill_groups": [
            {
                "label": "Seguridad y Redes",
                "skills": [
                    "Fundamentos de Ciberseguridad",
                    "Ethical Hacking",
                    "Redes",
                    "Control de Acceso y Validación",
                ],
            },
            {
                "label": "Desarrollo y Sistemas",
                "skills": ["Python", "PHP", "CodeIgniter", "Frappe Bench", "APIs REST"],
            },
            {
                "label": "Bases de Datos e Infraestructura",
                "skills": ["MySQL", "MariaDB", "Docker", "Soporte Técnico"],
            },
        ],
    },
    JobFocus.SOPORTE_INFRA.value: {
        "headline": "Especialista en Soporte Técnico, Redes, Sistemas y Contenedores",
        "summary": (
            "Egresado de Ingeniería de Sistemas y Técnico Certificado en Instalación de Software, "
            "Ensamblaje y Mantenimiento de Computadoras (ETA Don Bosco). Experiencia en soporte "
            "técnico, redes, mantenimiento de sistemas en producción, bases de datos MySQL/MariaDB "
            "y despliegue de aplicaciones en contenedores Docker."
        ),
        "skill_groups": [
            {
                "label": "Soporte e Infraestructura",
                "skills": [
                    "Soporte Técnico",
                    "Redes",
                    "Ensamblaje y Mantenimiento",
                    "Instalación de Software",
                    "Docker",
                ],
            },
            {
                "label": "Sistemas y Bases de Datos",
                "skills": ["MySQL", "MariaDB", "Python", "PHP", "CodeIgniter"],
            },
            {
                "label": "Operación ERP y Automatización",
                "skills": ["Frappe Bench", "APIs REST", "Reportes", "Automatización de Procesos"],
            },
        ],
    },
}

_DENSITY_CLASSES = ("density-normal", "density-compact", "density-ultra")


def _slugify(value: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")
    return clean[:48] or "vacante"


def _order_experiences(profile: MasterProfile, focus: str) -> list[dict[str, object]]:
    """Order verified experiences according to the target focus without altering facts."""
    exps = [exp.model_dump() for exp in profile.experience]
    if focus == JobFocus.FULLSTACK.value:
        exps.sort(key=lambda item: 0 if "STAS" in item["company"] else 1)
    else:
        exps.sort(key=lambda item: 0 if "Credisurgir" in item["company"] else 1)
    return exps


def _merge_verified_skills(
    base_groups: list[dict[str, object]],
    matched_skills: list[str],
    profile: MasterProfile,
) -> list[dict[str, object]]:
    """Append verified matched skills if not already listed, strictly excluding forbidden stacks."""
    excluded = {s.lower() for s in profile.honesty_rules.excluded_production_stacks}
    existing_lower = {
        str(item).lower() for group in base_groups for item in group["skills"]  # type: ignore[index]
    }
    extras = [
        skill
        for skill in matched_skills
        if skill.lower() not in existing_lower and skill.lower() not in excluded
    ]
    groups = [{"label": g["label"], "skills": list(g["skills"])} for g in base_groups]  # type: ignore[index]
    if extras:
        groups.append({"label": "Coincidencias Clave del Puesto", "skills": extras[:6]})
    return groups


def render_cv_html(
    profile: MasterProfile,
    evaluation: JobEvaluation,
    templates_dir: Path,
    density_class: str = "density-normal",
) -> str:
    """Render ATS-friendly single-column HTML for the candidate CV."""
    focus = evaluation.recommended_focus
    preset = _FOCUS_PROFILES.get(focus, _FOCUS_PROFILES[JobFocus.FULLSTACK.value])

    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("base_cv.html")
    skill_groups = _merge_verified_skills(
        preset["skill_groups"],  # type: ignore[arg-type]
        list(evaluation.matched_skills),
        profile,
    )

    html = template.render(
        density_class=density_class,
        candidate=profile.candidate,
        headline=preset["headline"],
        professional_summary=preset["summary"],
        skill_groups=skill_groups,
        experiences=_order_experiences(profile, focus),
        education=profile.education,
        certifications=profile.certifications,
    )

    plain_text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    validate_deliverable_text(plain_text, profile)
    return html


def generate_cv_pdf(
    profile: MasterProfile,
    job: Job,
    evaluation: JobEvaluation,
    output_dir: Path,
    templates_dir: Path,
) -> tuple[Path, int]:
    """Render an ATS-compliant 1-page PDF CV, auto-tightening density if needed."""
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = f"CV_{_slugify(job.company)}_{_slugify(job.title)}_{str(job.id)[:8]}.pdf"
    pdf_path = output_dir / filename

    chosen_doc = None
    for density in _DENSITY_CLASSES:
        html = render_cv_html(
            profile=profile,
            evaluation=evaluation,
            templates_dir=templates_dir,
            density_class=density,
        )
        doc = HTML(string=html, base_url=str(templates_dir.resolve())).render()
        if len(doc.pages) == 1:
            chosen_doc = doc
            break
        chosen_doc = doc

    if chosen_doc is None:
        raise RuntimeError("No se pudo renderizar el documento PDF.")

    page_count = len(chosen_doc.pages)
    if page_count != 1:
        raise ValueError(
            f"El CV generado excedió 1 página ({page_count} páginas) incluso en densidad máxima."
        )

    chosen_doc.write_pdf(str(pdf_path))
    return pdf_path, page_count


def generate_cover_letter(
    profile: MasterProfile,
    job: Job,
    evaluation: JobEvaluation,
) -> str:
    """Generate a concise, honest Spanish cover letter adapted to the application channel."""
    matched = ", ".join(evaluation.matched_skills[:6]) if evaluation.matched_skills else (
        "Python, PHP (CodeIgniter), MySQL/MariaDB y Docker"
    )
    channel_note = (
        "Adjunto mi currículum vitae actualizado para su consideración."
        if job.application_channel == ApplicationChannel.DIRECT_EMAIL.value
        else "Quedo atento a continuar el proceso mediante el canal indicado en la convocatoria."
    )

    letter = (
        f"Estimado equipo de selección de {job.company},\n\n"
        f"Me dirijo a ustedes para postular al cargo de {job.title}. "
        f"Soy egresado de Ingeniería de Sistemas (Universidad de Los Andes) y cuento con "
        f"experiencia comprobada desarrollando sistemas contables, módulos financieros bajo "
        f"normativa ASFI / Ley 393 y automatización de procesos en Credisurgir S.R.L. "
        f"(PHP / CodeIgniter, MySQL/MariaDB), así como desarrollo modular ERP en Python / "
        f"Frappe Bench, APIs REST y despliegue en Docker en STAS S.R.L.\n\n"
        f"Considero que mi perfil aporta valor directo al puesto gracias a mi experiencia práctica "
        f"en: {matched}. {channel_note}\n\n"
        f"Atentamente,\n"
        f"{profile.candidate.full_name}\n"
        f"Tel: {profile.candidate.phone} | {profile.candidate.email}\n"
        f"Portafolio: {profile.candidate.portfolio} | GitHub: {profile.candidate.github}"
    )
    validate_deliverable_text(letter, profile)
    return letter
