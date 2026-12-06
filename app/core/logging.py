import logging
from logging.handlers import TimedRotatingFileHandler

from app.core.config import Settings
from app.core.privacy import redact_text


class PrivacyFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact_text(super().format(record))

    def formatException(self, exc_info: object) -> str:
        return "Exception details withheld."


def configure_logging(settings: Settings) -> None:
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if settings.log_file:
        handlers.append(
            TimedRotatingFileHandler(
                settings.log_file,
                when="midnight",
                backupCount=0,  # Scheduled log cleanup is deferred until after M3.
                encoding="utf-8",
                utc=True,
                delay=True,
            )
        )

    formatter = PrivacyFormatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    for handler in handlers:
        handler.setFormatter(formatter)

    logging.basicConfig(
        level=log_level,
        force=True,
        handlers=handlers,
    )
    logging.getLogger("uvicorn.access").disabled = True
