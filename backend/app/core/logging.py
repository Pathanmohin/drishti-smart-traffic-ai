"""Structured logging setup for Smart Traffic AI backend."""

import logging
import sys


def setup_logging(debug: bool = False) -> None:
    """Configure consistent application logging without exposing secrets."""
    level = logging.DEBUG if debug else logging.INFO
    log_format = (
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    )

    logging.basicConfig(
        level=level,
        format=log_format,
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )

    # Reduce noisy third-party loggers unless debugging
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.INFO if debug else logging.WARNING
    )
    logging.getLogger("uvicorn.access").setLevel(logging.INFO)
