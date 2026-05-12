from __future__ import annotations

import logging
from pathlib import Path


def _collapse_path(relpath: Path, *, head: int = 1, tail: int = 2) -> str:
    parts = list(relpath.parts)
    anchor = relpath.anchor
    if anchor:
        parts = parts[1:]
    if len(parts) <= head + tail:
        collapsed = "/".join(parts)
    else:
        collapsed = "/".join(parts[:head] + ["..."] + parts[-tail:])

    if not anchor:
        return collapsed
    if not collapsed:
        return anchor
    return anchor.rstrip("/\\") + "/" + collapsed


class NewLineFormatter(logging.Formatter):
    """Add the log prefix to every line of a multi-line message."""

    def __init__(
        self,
        fmt: str | None = None,
        datefmt: str | None = None,
        style: str = "%",
        root_dir: str | Path | None = None,
        use_relpath: bool = False,
        path_head: int = 1,
        path_tail: int = 2,
    ) -> None:
        super().__init__(fmt=fmt, datefmt=datefmt, style=style)
        self.root_dir = Path(root_dir).resolve() if root_dir is not None else None
        self.use_relpath = use_relpath
        self.path_head = path_head
        self.path_tail = path_tail

    def _get_fileinfo(self, record: logging.LogRecord) -> str:
        if not self.use_relpath:
            return record.filename

        abs_path = getattr(record, "pathname", None)
        if not abs_path:
            return record.filename

        resolved = Path(abs_path).resolve()
        if self.root_dir is None:
            return _collapse_path(
                resolved,
                head=self.path_head,
                tail=self.path_tail,
            )

        try:
            relpath = resolved.relative_to(self.root_dir)
        except ValueError:
            return record.filename

        return _collapse_path(relpath, head=self.path_head, tail=self.path_tail)

    def format(self, record: logging.LogRecord) -> str:
        record.fileinfo = self._get_fileinfo(record)
        msg = super().format(record)
        if record.message:
            prefix = msg.split(record.message, 1)[0]
            msg = msg.replace("\n", "\n" + prefix)
        return msg


class ColoredFormatter(NewLineFormatter):
    """Add ANSI colors to the level name and static metadata."""

    COLORS = {
        "DEBUG": "\033[37m",
        "INFO": "\033[32m",
        "WARNING": "\033[33m",
        "ERROR": "\033[31m",
        "CRITICAL": "\033[35m",
    }
    GREY = "\033[90m"
    RESET = "\033[0m"

    def __init__(self, fmt: str | None = None, datefmt: str | None = None, style: str = "%", **kwargs) -> None:
        if fmt:
            fmt = fmt.replace("%(asctime)s", f"{self.GREY}%(asctime)s{self.RESET}")
            fmt = fmt.replace(
                "[%(fileinfo)s:%(lineno)d]",
                f"{self.GREY}[%(fileinfo)s:%(lineno)d]{self.RESET}",
            )
        super().__init__(fmt=fmt, datefmt=datefmt, style=style, **kwargs)

    def format(self, record: logging.LogRecord) -> str:
        original_levelname = record.levelname
        color = self.COLORS.get(original_levelname)
        if color:
            record.levelname = f"{color}{original_levelname}{self.RESET}"
        try:
            return super().format(record)
        finally:
            record.levelname = original_levelname
