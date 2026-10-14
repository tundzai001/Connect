import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn

from .config import get_settings


def configure_file_logging() -> None:
    log_dir = Path(__file__).resolve().parents[2] / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "server.log"
    root_logger = logging.getLogger()
    if any(getattr(handler, "baseFilename", None) == str(log_file) for handler in root_logger.handlers):
        return
    handler = RotatingFileHandler(log_file, maxBytes=5_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)


def run() -> None:
    configure_file_logging()
    settings = get_settings()
    uvicorn.run(
        "backend.control_plane.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":
    run()
