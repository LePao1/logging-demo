from __future__ import annotations

import os
import sys
from collections.abc import Callable
from multiprocessing import current_process
from typing import TextIO


def _add_prefix(file: TextIO, prefix: str) -> None:
    original_write: Callable[[str], int] = getattr(
        file,
        "_logging_demo_original_write",
        file.write,
    )

    start_new_line = True

    def write_with_prefix(text: str) -> int:
        nonlocal start_new_line

        if not text:
            return original_write(text)

        total_written = 0
        index = 0
        while index < len(text):
            if start_new_line:
                total_written += original_write(prefix)
                start_new_line = False

            next_index = text.find("\n", index)
            if next_index == -1:
                total_written += original_write(text[index:])
                break

            next_index += 1
            total_written += original_write(text[index:next_index])
            start_new_line = True
            index = next_index

        return total_written

    file._logging_demo_original_write = original_write  # type: ignore[attr-defined]
    file.write = write_with_prefix  # type: ignore[method-assign]


def decorate_logs(process_name: str | None = None) -> None:
    """Prefix stdout and stderr with process name and pid."""

    if process_name is None:
        process_name = current_process().name

    prefix = f"({process_name} pid={os.getpid()}) "
    _add_prefix(sys.stdout, prefix)
    _add_prefix(sys.stderr, prefix)
