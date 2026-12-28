"""An English word list (SCOWL, British and American) for on-screen words."""

from __future__ import annotations

import gzip
import re
from functools import lru_cache
from importlib import resources

from .text import plain

# Everyday words that the list lacks, mostly South African.
EXTRA = set("""
    app apps bakkie bakkies biltong boerewors braai braais chakalaka eftpos emoji
    emojis gogo jozi kasi koeksister koeksisters kota kotas lekker livestream
    loadshedding login logins mzansi online offline pap potjie rand rands
    robotics screenshot selfie selfies signup smartphone spaza spazas stokvel
    stokvels ubuntu veld vetkoek voetsek wifi website websites yebo
    csv docx gif jpeg jpg mp3 mp4 pdf png pptx svg xlsx zip
""".split())

_LETTERS = "abcdefghijklmnopqrstuvwxyz"


@lru_cache(maxsize=1)
def words() -> frozenset:
    data = resources.files("film_proofreader").joinpath("data/words.txt.gz").read_bytes()
    return frozenset(gzip.decompress(data).decode("ascii").split("\n")) | EXTRA


def is_word(word: str) -> bool:
    word = plain(word).strip("'-")
    if not word:
        return True
    known = words()
    if word in known or word.removesuffix("'s") in known or word.replace("'", "") in known:
        return True
    if "-" in word:
        return all(is_word(part) for part in word.split("-") if part)
    return False


def is_run_together(word: str, smallest: int = 3) -> bool:
    """Text readers often drop spaces: is this two or three whole words?"""
    word = plain(word)
    if len(word) < smallest * 2 or not re.fullmatch(r"[a-z]+", word):
        return False
    known = words()

    @lru_cache(maxsize=None)
    def split(start: int, parts: int) -> bool:
        if start == len(word):
            return parts >= 2
        if parts == 3:
            return False
        for end in range(start + smallest, len(word) + 1):
            if word[start:end] in known and split(end, parts + 1):
                return True
        return False

    return split(0, 0)


def suggestion(word: str) -> str:
    """A dictionary word one typing slip away, or ''."""
    word = plain(word)
    if not 3 <= len(word) <= 24 or not word.isalpha():
        return ""
    known = words()
    splits = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    swaps = [a + b[1] + b[0] + b[2:] for a, b in splits if len(b) > 1]
    inserts = [a + c + b for a, b in splits for c in _LETTERS]
    replaces = [a + c + b[1:] for a, b in splits if b for c in _LETTERS]
    deletes = [a + b[1:] for a, b in splits if b]
    for group in (swaps, inserts, deletes, replaces):
        for candidate in group:
            if candidate != word and candidate in known:
                return candidate
    return ""
