"""The report: findings, levels and the JSON shape."""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field

from . import __version__

LIKELY_WRONG = "likely-wrong"
PLEASE_CHECK = "please-check"
NOTE = "note"
LEVELS = (LIKELY_WRONG, PLEASE_CHECK, NOTE)

EXIT_OK = 0
EXIT_WRONG = 1
EXIT_COULD_NOT_CHECK = 2


@dataclass
class Picture:
    data: bytes
    mime: str = "image/jpeg"
    caption: str = ""


@dataclass
class Clip:
    data: bytes  # a WAV file
    caption: str = ""


@dataclass
class Finding:
    id: str
    level: str
    title: str
    detail: str
    where: str = "whole file"
    evidence: str = ""
    howToFix: str = ""
    # Used for ordering and for the HTML report only; never written to JSON.
    start: float = field(default=-1.0, compare=False)
    pictures: list = field(default_factory=list, compare=False, repr=False)
    clips: list = field(default_factory=list, compare=False, repr=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "level": self.level,
            "title": self.title,
            "detail": self.detail,
            "where": self.where,
            "evidence": self.evidence,
            "howToFix": self.howToFix,
        }


def timestamp(seconds: float) -> str:
    """12.34 -> '0:12.3'."""
    seconds = max(0.0, float(seconds))
    tenths = int(round(seconds * 10))
    minutes, tenths = divmod(tenths, 600)
    return f"{minutes}:{tenths // 10:02d}.{tenths % 10}"


def span(start: float, end: float) -> str:
    if end - start < 0.05:
        return timestamp(start)
    return f"{timestamp(start)} to {timestamp(end)}"


@dataclass
class Report:
    target: str
    findings: list = field(default_factory=list)
    notChecked: list = field(default_factory=list)
    checkedAt: str = field(
        default_factory=lambda: _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    # A check that was asked for could not run.
    incomplete: bool = False
    # Extra material for the HTML report, not part of the JSON.
    facts: dict = field(default_factory=dict)
    heard: list = field(default_factory=list)
    screen_texts: list = field(default_factory=list)

    def add(self, *findings: Finding) -> None:
        self.findings.extend(findings)

    def sorted_findings(self) -> list:
        return sorted(self.findings, key=lambda f: (LEVELS.index(f.level), f.start))

    def count(self, level: str) -> int:
        return sum(1 for f in self.findings if f.level == level)

    def to_dict(self) -> dict:
        return {
            "tool": "film-proofreader",
            "version": __version__,
            "target": self.target,
            "checkedAt": self.checkedAt,
            "summary": {
                "likelyWrong": self.count(LIKELY_WRONG),
                "pleaseCheck": self.count(PLEASE_CHECK),
                "notes": self.count(NOTE),
            },
            "findings": [f.to_dict() for f in self.sorted_findings()],
            "notChecked": list(self.notChecked),
        }

    def exit_code(self, fail_on: str = LIKELY_WRONG) -> int:
        failing = {LIKELY_WRONG}
        if fail_on == PLEASE_CHECK:
            failing.add(PLEASE_CHECK)
        if any(f.level in failing for f in self.findings):
            return EXIT_WRONG
        if self.incomplete:
            return EXIT_COULD_NOT_CHECK
        return EXIT_OK
