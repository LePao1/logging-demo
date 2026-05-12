from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from typing import Any

NEWLINE_BAR_FORMAT = (
    "{desc}: {percentage:3.0f}% Completed | {n_fmt}/{total_fmt} "
    "[{elapsed}<{remaining}, {rate_fmt}]\n"
)

_LINE_TQDM_CLASS: type[Any] | None = None


class NullProgressBar:
    """No-op progress bar used when progress display is disabled."""

    def __init__(self, total: int | None = None, desc: str | None = None) -> None:
        self.total = total
        self.desc = desc or ""
        self.n = 0
        self.postfix = ""
        self.format_dict = {"elapsed": 0.0}

    def update(self, n: int = 1) -> None:
        self.n += n

    def refresh(self) -> None:
        return

    def close(self) -> None:
        return

    def set_description(self, desc: str) -> None:
        self.desc = desc

    def __enter__(self) -> "NullProgressBar":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def should_show_progress(
    *,
    enabled: bool = True,
    only_primary: bool = False,
    process_rank: int | None = None,
    is_primary_process: bool | None = None,
) -> bool:
    """Decide whether the current process should render a progress bar."""

    if not enabled:
        return False
    if is_primary_process is not None:
        return is_primary_process
    if only_primary:
        return process_rank in (None, 0)
    return True


def _resolve_tqdm(tqdm_factory: Callable[..., Any] | None) -> Callable[..., Any]:
    if tqdm_factory is not None:
        return tqdm_factory

    try:
        from tqdm.auto import tqdm
    except ImportError as exc:
        raise RuntimeError(
            "tqdm is required for visible progress bars. Install it or call "
            "progress(..., enabled=False)."
        ) from exc

    return tqdm


def _resolve_line_tqdm() -> Callable[..., Any]:
    global _LINE_TQDM_CLASS
    if _LINE_TQDM_CLASS is not None:
        return _LINE_TQDM_CLASS

    base_tqdm = _resolve_tqdm(None)

    class LineTqdm(base_tqdm):
        @staticmethod
        def status_printer(file):
            fp = file
            fp_flush = getattr(fp, "flush", lambda: None)

            def print_status(text: str) -> None:
                if not text:
                    return
                fp.write(text)
                if not text.endswith("\n"):
                    fp.write("\n")
                fp_flush()

            return print_status

    _LINE_TQDM_CLASS = LineTqdm
    return LineTqdm


def progress(
    iterable: Iterable[Any] | None = None,
    *,
    total: int | None = None,
    desc: str | None = None,
    enabled: bool = True,
    only_primary: bool = False,
    process_rank: int | None = None,
    is_primary_process: bool | None = None,
    line_mode: bool = True,
    tqdm_factory: Callable[..., Any] | None = None,
    **tqdm_kwargs: Any,
) -> Any:
    """Create a vLLM-style tqdm progress bar.

    Key ideas borrowed from vLLM:

    - only render on one representative process when desired
    - prefer line-based progress output in multi-process systems
    - fall back to a no-op progress bar when display is disabled
    """

    visible = should_show_progress(
        enabled=enabled,
        only_primary=only_primary,
        process_rank=process_rank,
        is_primary_process=is_primary_process,
    )

    if not visible and iterable is not None:
        return iterable
    if not visible:
        return NullProgressBar(total=total, desc=desc)

    tqdm_func = _resolve_line_tqdm() if line_mode and tqdm_factory is None else _resolve_tqdm(tqdm_factory)
    if line_mode:
        tqdm_kwargs.setdefault("bar_format", NEWLINE_BAR_FORMAT)
    return tqdm_func(iterable, total=total, desc=desc, **tqdm_kwargs)


class PercentProgressLogger:
    """Log background-task progress in coarse percentage steps.

    This follows the same philosophy vLLM uses for tasks where animated bars
    are a poor fit, such as background prefetching or heavily concurrent work.
    """

    def __init__(
        self,
        logger: logging.Logger,
        desc: str,
        total: int,
        *,
        step_percent: int = 10,
        level: int = logging.INFO,
    ) -> None:
        if total <= 0:
            raise ValueError("total must be greater than 0")
        if step_percent <= 0 or step_percent > 100:
            raise ValueError("step_percent must be between 1 and 100")

        self.logger = logger
        self.desc = desc
        self.total = total
        self.step_percent = step_percent
        self.level = level
        self.completed = 0
        self._next_percent = step_percent
        self._start_time = time.perf_counter()

        self.logger.log(self.level, "%s started", self.desc)

    def update(self, amount: int = 1) -> None:
        if amount < 0:
            raise ValueError("amount must not be negative")

        self.completed = min(self.completed + amount, self.total)
        percent = int((100 * self.completed) / self.total)

        while self._next_percent <= 100 and percent >= self._next_percent:
            self.logger.log(
                self.level,
                "%s: %d%% (%d/%d)",
                self.desc,
                self._next_percent,
                self.completed,
                self.total,
            )
            self._next_percent += self.step_percent

    def close(self) -> None:
        elapsed = time.perf_counter() - self._start_time
        if self.completed >= self.total:
            self.logger.log(self.level, "%s finished in %.2fs", self.desc, elapsed)
        else:
            percent = int((100 * self.completed) / self.total)
            self.logger.log(
                self.level,
                "%s stopped at %d%% (%d/%d) after %.2fs",
                self.desc,
                percent,
                self.completed,
                self.total,
                elapsed,
            )

    def __enter__(self) -> "PercentProgressLogger":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
