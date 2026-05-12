from __future__ import annotations

import functools
import time
from collections.abc import Callable
from typing import Any


class lazy:
    """Evaluate a zero-argument callable only if the log is formatted."""

    __slots__ = ("_factory",)

    def __init__(self, factory: Callable[[], Any]) -> None:
        self._factory = factory

    def __str__(self) -> str:
        return str(self._factory())

    def __repr__(self) -> str:
        return str(self)


def logtime(logger, msg: str | None = None):
    """Decorator that logs elapsed time at DEBUG level."""

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            result = func(*args, **kwargs)
            elapsed = time.perf_counter() - start
            prefix = msg or f"Function '{func.__module__}.{func.__qualname__}'"
            logger.debug("%s: Elapsed time %.7f secs", prefix, elapsed)
            return result

        return wrapper

    return decorator
