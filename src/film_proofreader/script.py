"""Read a plain-text script.

Spoken lines are checked against the sound. Lines that start with "SCREEN:"
or "ON SCREEN:" are words that should appear in the picture. Text in [square]
or (round) brackets is a direction and is ignored, as are lines starting with
"#" and speaker labels written in capitals ("MUM:").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .text import join_big_numbers

_SCREEN = re.compile(r"^\s*(?:on[ -]?screen(?:\s+text)?|screen|super|title card)\s*:\s*(.*)$", re.I)
_SPEAKER = re.compile(r"^\s*(?:[A-Z][A-Z0-9 .'&-]{0,28}|Narrator|Voice[ -]?over|Voice|VO)\s*:\s+")
_DIRECTION = re.compile(r"\[[^\]]*\]|\([^)]*\)")


@dataclass
class Script:
    words: list = field(default_factory=list)  # spoken words as written
    sentence: list = field(default_factory=list)  # sentence number of each word
    screen_lines: list = field(default_factory=list)

    def sentence_words(self, number: int) -> list:
        return [i for i, s in enumerate(self.sentence) if s == number]


def parse_script(source: str) -> Script:
    script = Script()
    number = 0
    for line in source.lstrip("\ufeff").splitlines():
        if line.lstrip().startswith("#"):
            continue
        screen = _SCREEN.match(line)
        if screen:
            if screen.group(1).strip():
                script.screen_lines.append(screen.group(1).strip().strip('"'))
            continue
        line = _DIRECTION.sub(" ", line)
        line = _SPEAKER.sub("", line)
        line = join_big_numbers(line.replace("**", "").replace("__", ""))
        for sentence in re.split(r"(?<=[.!?\u2026])[\"'\u201d\u2019]?\s+", line.strip()):
            words = [w for w in re.split(r"[\s\u2013\u2014]+", sentence) if re.search(r"[\w&%]", w)]
            if not words:
                continue
            script.words.extend(words)
            script.sentence.extend([number] * len(words))
            number += 1
    return script
