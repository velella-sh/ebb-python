"""Read release line states from one file: https://velella.sh/ebb/spec/line-index/."""

import json
import re
import zlib
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from urllib.parse import unquote

_MIB = 1024 * 1024
_STATES = ("active", "quiet", "superseded")
_LINE = re.compile(r"v?([0-9]+)(?:\.([0-9]+))?")
_LAST_DAY = 2_932_896


@dataclass(frozen=True)
class LineState:
    """The state of one release line on the day it was observed.

    It is an observation beside a verdict: a quiet or superseded line is not end of life.
    """

    purl: str
    line: str
    state: str
    date: str
    url: str
    observed: str


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(f"Invalid line index: {reason}.")


def _within(value: Any, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def _inflate(data: bytes, limit: int) -> tuple[Any, int]:
    """Inflate one zlib stream, stopping as soon as it passes ``limit`` bytes."""
    stream = zlib.decompressobj()
    try:
        raw = stream.decompress(data, limit + 1)
        _require(len(raw) <= limit, "a part inflates past its length")
        _require(stream.eof, "a part is truncated")
        return json.loads(raw.decode("utf-8")), len(raw)
    except (zlib.error, UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("Invalid line index: a part does not inflate to JSON.") from None


class LineIndex:
    """The line states of many packages. Build one with :func:`open_line_index`."""

    def __init__(self, data: bytes) -> None:
        _require(16 <= len(data) <= 64 * _MIB, "wrong size")
        file = bytes(data)
        _require(file[:4] == b"EBLI", "not a line index")
        _require(file[4] == 1, "unsupported major version")
        _require(file[6:8] == b"\0\0", "reserved bytes are set")
        _require(int.from_bytes(file[12:16], "big") == len(file), "truncated or extended")
        length = int.from_bytes(file[8:12], "big")
        _require(0 < length <= min(_MIB, len(file) - 16), "directory length")
        offset = 16 + length
        directory = _inflate(file[16:offset], 4 * _MIB)[0]
        _require(
            isinstance(directory, dict)
            and isinstance(directory.get("sources"), dict)
            and isinstance(directory.get("blocks"), list),
            "directory",
        )
        for source in directory["sources"].values():
            _require(
                isinstance(source, dict)
                and isinstance(source.get("url"), str)
                and isinstance(source.get("observed"), str),
                "source",
            )
        self._file = file
        self._sources: dict[str, dict[str, str]] = directory["sources"]
        self._firsts: list[str] = []
        self._blocks: list[tuple[int, int, int]] = []
        previous = ""
        for entry in directory["blocks"]:
            _require(isinstance(entry, list) and len(entry) >= 3, "block entry")
            first, compressed, raw = entry[:3]
            _require(isinstance(first, str) and first > previous, "block order")
            _require(
                _within(compressed, 1, min(_MIB, len(file) - offset))
                and _within(raw, 1, 4 * _MIB),
                "block length",
            )
            previous = first
            self._firsts.append(first)
            self._blocks.append((offset, offset + compressed, raw))
            offset += compressed
        _require(offset == len(file), "block lengths do not fill the file")

    @property
    def observed(self) -> dict[str, str]:
        """UTC observation day by package URL type. An absent type was not covered."""
        return {kind: source["observed"] for kind, source in self._sources.items()}

    def lookup(self, purl: str) -> list[LineState]:
        """Every line state of a versionless package URL in canonical form."""
        position = bisect_right(self._firsts, purl) - 1
        if position < 0:
            return []
        start, end, raw = self._blocks[position]
        records, length = _inflate(self._file[start:end], raw)
        _require(
            length == raw and isinstance(records, dict) and self._firsts[position] in records,
            "block content",
        )
        if purl not in records:
            return []
        record = records[purl]
        kind, _, path = purl.removeprefix("pkg:").partition("/")
        source = self._sources.get(kind)
        _require(
            source is not None
            and isinstance(record, list)
            and bool(record)
            and isinstance(record[0], str),
            "record",
        )
        name = record[0] or unquote(path)
        states = []
        day = 0
        for entry in record[1:]:
            _require(isinstance(entry, list) and len(entry) >= 3, "line entry")
            code, delta, version = entry[:3]
            _require(
                _within(code, 0, 2)
                and _within(delta, -_LAST_DAY, _LAST_DAY)
                and isinstance(version, str),
                "line entry",
            )
            match = _LINE.match(version)
            _require(match is not None, "release version")
            major, minor = match.groups()
            line = f"0.{minor or '0'}" if major == "0" else major
            day += delta
            _require(0 <= day <= _LAST_DAY, "line date")
            states.append(
                LineState(
                    purl=purl,
                    line=line,
                    state=_STATES[code],
                    date=(date(1970, 1, 1) + timedelta(days=day)).isoformat(),
                    url=source["url"].replace("{name}", name).replace("{version}", version),
                    observed=source["observed"],
                )
            )
        return states


def open_line_index(data: bytes) -> LineIndex:
    """Open a line index. Verify the signature first: this checks structure only."""
    return LineIndex(data)
