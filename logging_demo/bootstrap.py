from __future__ import annotations

import json
import logging
import os
import sys
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from logging import Logger
from logging.config import dictConfig
from pathlib import Path
from types import MethodType
from typing import Any, Generator, cast

from .formatters import ColoredFormatter, NewLineFormatter

DEFAULT_FORMAT = "%(levelname)s %(asctime)s [%(fileinfo)s:%(lineno)d] %(message)s"
DEFAULT_DATE_FORMAT = "%m-%d %H:%M:%S"

_LOGGED_ONCE_KEYS: set[tuple[int, int, str, tuple[object, ...]]] = set()
_LOGGED_ONCE_LOCK = threading.Lock()


def _env_name(prefix: str, name: str) -> str:
    return f"{prefix}_{name}" if prefix else name


def _get_bool_env(prefix: str, name: str, default: bool) -> bool:
    raw = os.getenv(_env_name(prefix, name))
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _make_hashable(value: object) -> object:
    try:
        hash(value)
        return value
    except TypeError:
        return repr(value)


def _log_once(logger: Logger, level: int, msg: str, args: tuple[object, ...]) -> None:
    key = (id(logger), level, msg, tuple(_make_hashable(arg) for arg in args))
    with _LOGGED_ONCE_LOCK:
        if key in _LOGGED_ONCE_KEYS:
            return
        _LOGGED_ONCE_KEYS.add(key)

    logger.log(level, msg, *args, stacklevel=3)


@dataclass(frozen=True)
class LoggingSettings:
    configure_logging: bool = True
    log_level: str = "INFO"
    log_stream: str = "stdout"
    log_prefix: str = ""
    log_color: str = "auto"
    log_config_path: str | None = None

    @classmethod
    def from_env(cls, prefix: str = "APP") -> "LoggingSettings":
        return cls(
            configure_logging=_get_bool_env(prefix, "CONFIGURE_LOGGING", True),
            log_level=os.getenv(_env_name(prefix, "LOG_LEVEL"), "INFO").upper(),
            log_stream=os.getenv(_env_name(prefix, "LOG_STREAM"), "stdout").lower(),
            log_prefix=os.getenv(_env_name(prefix, "LOG_PREFIX"), ""),
            log_color=os.getenv(_env_name(prefix, "LOG_COLOR"), "auto").lower(),
            log_config_path=os.getenv(_env_name(prefix, "LOG_CONFIG_PATH")),
        )


class _DemoLogger(Logger):
    def debug_once(self, msg: str, *args: object) -> None:
        _log_once(self, logging.DEBUG, msg, args)

    def info_once(self, msg: str, *args: object) -> None:
        _log_once(self, logging.INFO, msg, args)

    def warning_once(self, msg: str, *args: object) -> None:
        _log_once(self, logging.WARNING, msg, args)


_PATCHED_METHODS = {
    "debug_once": _DemoLogger.debug_once,
    "info_once": _DemoLogger.info_once,
    "warning_once": _DemoLogger.warning_once,
}


def _use_color(settings: LoggingSettings) -> bool:
    if os.getenv("NO_COLOR", "0") != "0":
        return False
    if settings.log_color == "0":
        return False
    if settings.log_color == "1":
        return True
    stream = sys.stdout if settings.log_stream == "stdout" else sys.stderr
    return hasattr(stream, "isatty") and stream.isatty()


def _resolve_stream(log_stream: str) -> str:
    if log_stream in {"stdout", "ext://sys.stdout"}:
        return "ext://sys.stdout"
    if log_stream in {"stderr", "ext://sys.stderr"}:
        return "ext://sys.stderr"
    raise ValueError("log_stream must be 'stdout' or 'stderr'")


def _build_default_config(
    logger_name: str,
    settings: LoggingSettings,
    root_dir: str | Path | None,
) -> dict[str, Any]:
    formatter_name = "color" if _use_color(settings) else "plain"
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "plain": {
                "()": NewLineFormatter,
                "format": f"{settings.log_prefix}{DEFAULT_FORMAT}",
                "datefmt": DEFAULT_DATE_FORMAT,
                "root_dir": str(root_dir) if root_dir is not None else None,
                "use_relpath": settings.log_level == "DEBUG",
            },
            "color": {
                "()": ColoredFormatter,
                "format": f"{settings.log_prefix}{DEFAULT_FORMAT}",
                "datefmt": DEFAULT_DATE_FORMAT,
                "root_dir": str(root_dir) if root_dir is not None else None,
                "use_relpath": settings.log_level == "DEBUG",
            },
        },
        "handlers": {
            "default": {
                "class": "logging.StreamHandler",
                "formatter": formatter_name,
                "level": settings.log_level,
                "stream": _resolve_stream(settings.log_stream),
            }
        },
        "loggers": {
            logger_name: {
                "handlers": ["default"],
                "level": settings.log_level,
                "propagate": False,
            }
        },
    }


def configure_logging(
    logger_name: str = "app",
    *,
    settings: LoggingSettings | None = None,
    env_prefix: str = "APP",
    root_dir: str | Path | None = None,
) -> None:
    """Configure a named logger tree for an application."""

    settings = settings or LoggingSettings.from_env(env_prefix)

    if not settings.configure_logging and settings.log_config_path:
        raise RuntimeError(
            "log_config_path implies configure_logging=True; either enable logging "
            "configuration or remove the config path"
        )

    if not settings.configure_logging:
        return

    config = _build_default_config(logger_name, settings, root_dir)
    if settings.log_config_path:
        config_path = Path(settings.log_config_path)
        if not config_path.exists():
            raise RuntimeError(f"Logging config file does not exist: {config_path}")
        config = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("Logging config must decode to a JSON object")

    dictConfig(config)


def init_logger(name: str) -> _DemoLogger:
    logger = logging.getLogger(name)
    for method_name, method in _PATCHED_METHODS.items():
        setattr(logger, method_name, MethodType(method, logger))
    return cast(_DemoLogger, logger)


@contextmanager
def suppress_logging(level: int = logging.INFO) -> Generator[None, Any, None]:
    current_level = logging.root.manager.disable
    logging.disable(level)
    try:
        yield
    finally:
        logging.disable(current_level)
