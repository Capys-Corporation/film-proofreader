"""Read a plain-text script.

Spoken lines are checked against the sound. Lines that start with "SCREEN:"
or "ON SCREEN:" are words that should appear in the picture. Text in [square]
or (round) brackets is a direction and is ignored, as are lines starting with
"#" and speaker labels written in capitals ("MUM:"). A subtitle file (SRT or
WebVTT) also works: its timings are ignored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .text import join_big_numbers

_SCREEN = re.compile(r"^\s*(?:on[ -]?screen(?:\s+text)?|screen|super|title card)\s*:\s*(.*)$", re.I)
_SPEAKER = re.compile(r"^\s*(?:[A-Z][A-Z0-9 .'&-]{0,28}|Narrator|Voice[ -]?over|Voice|VO)\s*:\s+")
# No bracket inside a bracket: this keeps a line of a million "[" quick to read.
_DIRECTION = re.compile(r"\[[^\[\]]*\]|\([^()]*\)")
MAX_WORDS = 5000
MAX_SCREEN_LINES = 200


@dataclass
class Script:
    words: list = field(default_factory=list)  # spoken words as written
    sentence: list = field(default_factory=list)  # sentence number of each word
    screen_lines: list = field(default_factory=list)

    def sentence_words(self, number: int) -> list:
        return [i for i, s in enumerate(self.sentence) if s == number]


_TIMING = re.compile(r"^\s*(?:\d+:)?\d{1,2}:\d{2}[.,]\d{1,3}\s*-->")


def _from_subtitles(source: str) -> str:
    """The words of an SRT or WebVTT file, one paragraph, timings removed."""
    words = []
    for block in re.split(r"\n\s*\n", source.replace("\r", "")):
        lines = block.split("\n")
        for i, line in enumerate(lines):
            if _TIMING.match(line):
                words.extend(re.sub(r"<[^<>]*>|\{[^{}]*\}", "", text).strip() for text in lines[i + 1:])
                break
    return " ".join(w for w in words if w)


def parse_script(source: str) -> Script:
    script = Script()
    number = 0
    source = source.lstrip("\ufeff")
    if any(_TIMING.match(line) for line in source.splitlines()):
        source = _from_subtitles(source)
    for line in source.splitlines():
        if line.lstrip().startswith("#"):
            continue
        screen = _SCREEN.match(line)
        if screen:
            if screen.group(1).strip() and len(script.screen_lines) < MAX_SCREEN_LINES:
                script.screen_lines.append(screen.group(1).strip().strip('"')[:300])
            continue
        line = _DIRECTION.sub(" ", line)
        line = _SPEAKER.sub("", line)
        line = join_big_numbers(line.replace("**", "").replace("__", ""))
        for sentence in re.split(r"(?<=[.!?\u2026])[\"'\u201d\u2019]?\s+", line.strip()):
            words = [w[:200] for w in re.split(r"[\s\u2013\u2014]+", sentence) if re.search(r"[\w&%]", w)]
            if not words:
                continue
            if len(script.words) + len(words) > MAX_WORDS:
                raise ValueError(f"the script is longer than {MAX_WORDS} words; this tool is for short films")
            script.words.extend(words)
            script.sentence.extend([number] * len(words))
            number += 1
    return script
