import logging
from copy import deepcopy
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn

from .config import get_settings


class PollingAccessLogFilter(logging.Filter):
    """Keep control actions and failures visible without routine polling noise."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if not isinstance(args, tuple) or len(args) != 5:
            return True
        _, method, path, _, status = args
        return not (
            method in {"GET", "HEAD"}
            and isinstance(path, str)
            and path.split("?", 1)[0] in {"/api/devices", "/health/ready"}
            and isinstance(status, int)
            and status in {200, 304}
        )


class UvicornWebsocketFilter(logging.Filter):
    """Filter out routine connection open/closed messages from WebSocket clients."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if record.levelname == "ERROR" and "data transfer failed" in message:
            return False
        return not (
            record.levelno <= logging.INFO
            and message in {"connection open", "connection closed"}
        )


def configure_file_logging(level: str = "info") -> None:
    log_dir = Path(__file__).resolve().parents[2] / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "server.log"
    root_logger = logging.getLogger()
    root_logger.setLevel(uvicorn.config.LOG_LEVELS[level])
    if any(getattr(handler, "baseFilename", None) == str(log_file) for handler in root_logger.handlers):
        return
    handler = RotatingFileHandler(log_file, maxBytes=5_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root_logger.addHandler(handler)


def run() -> None:
    logging.getLogger("uvicorn.error").addFilter(UvicornWebsocketFilter())
    settings = get_settings()
    configure_file_logging(settings.log_level)
    log_config = deepcopy(uvicorn.config.LOGGING_CONFIG)
    if not settings.access_log_polling_enabled:
        log_config.setdefault("filters", {})["quiet_polling"] = {"()": PollingAccessLogFilter}
        log_config["handlers"]["access"]["filters"] = ["quiet_polling"]
    uvicorn.run(
        "backend.control_plane.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        log_level=settings.log_level,
        use_colors=settings.log_use_colors,
        access_log=settings.access_log_enabled,
        log_config=log_config,
    )


if __name__ == "__main__":
    run()
