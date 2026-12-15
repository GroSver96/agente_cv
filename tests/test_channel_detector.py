from app.domain.schemas import ApplicationChannel
from app.services.channel_detector import detect_application_channel


def test_detects_direct_email() -> None:
    channel, target = detect_application_channel(
        "Enviar CV actualizado a talento@empresa.bo con asunto Desarrollador.",
        "https://www.trabajopolis.bo/oferta/123",
    )
    assert channel == ApplicationChannel.DIRECT_EMAIL
    assert target == "talento@empresa.bo"


def test_detects_evaluar_and_yondur_and_forms() -> None:
    ch1, t1 = detect_application_channel("Postular en https://app.evaluar.com/job/999")
    assert ch1 == ApplicationChannel.EVALUAR
    assert t1 == "https://app.evaluar.com/job/999"

    ch2, _ = detect_application_channel("Completa tu perfil en la plataforma Yondur.")
    assert ch2 == ApplicationChannel.YONDUR

    ch3, t3 = detect_application_channel("Regístrate en https://forms.gle/abc123XYZ")
    assert ch3 == ApplicationChannel.GOOGLE_FORMS
    assert t3 == "https://forms.gle/abc123XYZ"


def test_detects_qr_and_portal_internal() -> None:
    ch_qr, _ = detect_application_channel("Escanea el código QR de la publicación para postular.")
    assert ch_qr == ApplicationChannel.QR

    ch_portal, t_portal = detect_application_channel(
        "Postula mediante el botón de la plataforma.",
        "https://www.trabajito.com.bo/empleo/desarrollador-php",
    )
    assert ch_portal == ApplicationChannel.PORTAL_INTERNAL
    assert t_portal == "https://www.trabajito.com.bo/empleo/desarrollador-php"
