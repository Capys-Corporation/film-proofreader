"""Small builders shared by the tests."""

import numpy as np

from film_proofreader.fit import STEP, Sound
from film_proofreader.screen import ScreenText
from film_proofreader.speech import Word


def words(sentence: str, start: float = 0.0, step: float = 0.4, prob: float = 0.95) -> list:
    return [Word(w, start + i * step, start + i * step + step * 0.9, prob)
            for i, w in enumerate(sentence.split())]


def on_screen(text: str, start: float = 1.0, end: float = 4.0, score: float = 0.98,
              height: float = 0.05, readings: int = 4, agreement: float = 1.0,
              y: float = 100.0) -> ScreenText:
    return ScreenText(text, start, end, score, height, readings, agreement,
                      box=(50.0, y, 600.0, y + 60.0))


def ids(findings: list) -> list:
    return [(f.id, f.level) for f in findings]


_PIECES = [*"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'",
           *(f"\u2581{c}" for c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"), "er", ",", ".", "<blk>"]


def sound_of(text: str, sure: float = 0.98, pause: int = 3) -> tuple:
    """A made-up second listener that heard exactly this. Returns (sound, seconds)."""
    blank = len(_PIECES) - 1

    def row(number):
        out = np.full(len(_PIECES), np.log((1 - sure) / (len(_PIECES) - 1)))
        out[number] = np.log(sure)
        return out

    rows = [row(blank)] * pause
    for word in text.split():
        for i, letter in enumerate([*word[:-2], "er"] if len(word) > 3 and word.endswith("er") else word):
            rows += [row(_PIECES.index(letter if i or letter in ",." else f"\u2581{letter}")), row(blank)]
    rows += [row(blank)] * pause
    return Sound(np.array(rows), list(_PIECES)), len(rows) * STEP
