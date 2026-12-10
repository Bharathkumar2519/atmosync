from __future__ import annotations

from pathlib import Path
from typing import Protocol

from common.models import TelemetryEvent


class Sink(Protocol):
    def write(self, events: list[TelemetryEvent]) -> None: ...
    def close(self) -> None: ...


class JsonlSink:
    """Stage 2 sink: appends events to a local file. Stage 3 adds a Snowflake sink."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._fh = path.open("a", encoding="utf-8", newline="\n")

    def write(self, events: list[TelemetryEvent]) -> None:
        self._fh.write("".join(e.model_dump_json() + "\n" for e in events))
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()