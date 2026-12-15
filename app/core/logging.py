import logging
import sys


def configure_logging(level: str = "INFO") -> None:
    """Configure structured stdout logging for Docker and local runs."""
    log_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
    # Evitar que httpx imprima URLs completas con el token del bot de Telegram en logs
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
