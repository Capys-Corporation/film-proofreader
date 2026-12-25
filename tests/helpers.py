"""Small builders shared by the tests."""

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
