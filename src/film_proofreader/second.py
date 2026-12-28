"""Does the second listener settle a difference in favour of the script?

A difference is only worth somebody's time when neither listener can find the
script's words in the sound. Two ways of finding them, the first as in ROVER,
where independent recognisers vote on each word:

1. the second listener wrote down exactly the script's words there, or
2. between the nearest words it did write down as in the script, the script's
   words explain the sound nearly as well as anything else could (see fit.py).
"""

from __future__ import annotations

import numpy as np

from .align import align, differences
from .fit import ANYTHING, LOOSE, STEP, Sound
from .spelling import EXTRA, is_word
from .text import is_address, plain, said_aloud, tokens

# How many times less likely than "anything at all" the words may be: e to this power.
# Measured on nineteen adverts: right words that were hard to hear cost up to 4.0, wrong
# ones from 4.4 (a few less, see docs/ACCURACY.md); right names up to 2.5, wrong ones from 3.8.
ENOUGH = 4.25
ENOUGH_FOR_A_NAME = 3.25
# When even the neighbours do not explain the sound, nothing is settled.
NEIGHBOURS = 12.0
FARTHEST = 8  # words between a difference and the word that anchors it


class SecondOpinion:
    def __init__(self, script_words: list, script_toks: list, names: list, sound: Sound, rewrite):
        """`rewrite(tokens)` turns accepted ways of saying a name into the name."""
        self.words, self.toks, self.names, self.sound = script_words, script_toks, names, sound
        self.heard = sound.words()
        self.heard_toks = rewrite(tokens([w.text for w in self.heard]))
        self.ops = align([t.canon for t in script_toks], [t.canon for t in self.heard_toks])
        self.place = {}  # script token -> (first, last + 1) heard token, where they agree
        for op in self.ops:
            if op.kind == "match":
                for i in range(op.i1, op.i2):
                    self.place[i] = (op.j1, op.j2)
        self.share = len(self.place) / max(1, len(script_toks))
        self.name_words = {plain(part).strip(".,!?'") for n in names for v in [n.text, *n.also] for part in v.split()}

    def same_words(self, i1: int, i2: int) -> bool:
        """Did it write down these script tokens and their neighbours without a break?"""
        first, last = i1 - 1, i2
        at = 0 if first < 0 else None
        for i in range(max(first, 0), min(last, len(self.toks) - 1) + 1):
            if i not in self.place:
                return False
            begins, ends = self.place[i]
            if at is not None and begins != at and ends != at:
                return False
            at = ends
        return last < len(self.toks) or at == len(self.heard_toks)

    def heard_there(self, i1: int, i2: int) -> list:
        """Its own words between the neighbours, when it wrote down exactly the script's."""
        if not self.same_words(i1, i2) or i1 >= i2:
            return []
        return self.heard[self.heard_toks[self.place[i1][0]].src:self.heard_toks[self.place[i2 - 1][1] - 1].src_end + 1]

    def passage(self, i1: int, i2: int):
        """Its words for a passage it followed: (i1, i2, how many agree, words) or None.

        The passage grows by up to three words on each side, to where it wrote
        down the script's word.
        """
        agree = sum(i in self.place for i in range(i1, i2))
        if agree < 0.6 * (i2 - i1):
            return None
        first, last = i1, i2
        while first > 0 and first - 1 not in self.place:
            first -= 1
        while last < len(self.toks) and last not in self.place:
            last += 1
        if i1 - first > 3 or last - i2 > 3:
            return None
        a = self.heard_toks[self.place[first - 1][1] - 1].src_end + 1 if first > 0 else 0
        b = self.heard_toks[self.place[last][0]].src if last < len(self.toks) else len(self.heard)
        return (first, last, agree, self.heard[a:b]) if a < b else None

    def _whole_word(self, word: int):
        """(start, end) in seconds of a script word that it wrote down too, or None."""
        inside = [i for i, t in enumerate(self.toks) if t.src <= word <= t.src_end]
        if not inside or any(i not in self.place for i in inside):
            return None
        first, last = self.place[inside[0]][0], self.place[inside[-1]][1] - 1
        return self.heard[self.heard_toks[first].src].start, self.heard[self.heard_toks[last].src_end].end

    def _marked(self, words: list) -> str:
        """The words as said, with a mark on names and other words no dictionary has."""
        said = (said_aloud(words) or [""])[0]
        return " ".join(self._mark(w) for w in said.split())

    @staticmethod
    def _unknown(word: str) -> bool:
        """No word the listener will have learnt to spell: another language, a made-up name."""
        return len(word) > 2 and (word in EXTRA or not is_word(word))

    def _mark(self, word: str) -> str:
        return LOOSE + word if len(word) > 1 and (word in self.name_words or self._unknown(word)) else word

    def _surroundings(self, i1: int, i2: int):
        """(first word, last word, text before, text after, start, end, their own score) or None."""
        if i1 < i2:
            first, last = self.toks[i1].src, self.toks[i2 - 1].src_end
        else:  # something was added between two words
            last = self.toks[i1 - 1].src_end if i1 else -1
            first = self.toks[i1].src if i1 < len(self.toks) else len(self.words)
            if first <= last:  # inside one word, such as an address
                first = last
            else:
                first, last = last + 1, first - 1
        before, after = first - 1, last + 1
        start, end = 0.0, len(self.sound.rows) * STEP
        while before >= 0:
            if (time := self._whole_word(before)) is not None:
                start = time[0]
                break
            before -= 1
        while after < len(self.words):
            if (time := self._whole_word(after)) is not None:
                end = time[1]
                break
            after += 1
        if first - before > FARTHEST or after - last > FARTHEST or end <= start:
            return None
        left = self._marked(self.words[max(before, 0):first])
        right = self._marked(self.words[last + 1:after + 1])
        own = self.sound.score(f"{left} {ANYTHING} {right}", start, end)
        return (first, last, left, right, start, end, own) if own >= -NEIGHBOURS else None

    def fit(self, i1: int, i2: int) -> float:
        """How well the script's words fit between their neighbours; 0 is perfect."""
        found = self._surroundings(i1, i2)
        if found is None:
            return -99.0
        first, last, left, right, start, end, own = found
        ways = []
        for way in said_aloud(self.words[first:last + 1]) or [""]:
            said = way.split()
            foreign = any(self._unknown(w) for w in said)  # then the small words beside it are too: "Ke a leboha"
            ways.append(" ".join(LOOSE + w if foreign and len(w) > 1 else self._mark(w) for w in said))
        return max(self.sound.score(f"{left} {way} {right}", start, end) for way in ways) - own

    def narrow(self, i1: int, i2: int) -> tuple:
        """The smallest part of these script tokens that holds the whole difference.

        "Chase. Capys" heard as "chess Capis" is a question about "Chase" only.
        """
        if i2 - i1 < 2 or (found := self._surroundings(i1, i2)) is None:
            return i1, i2
        first, last, left, right, start, end, own = found
        words = self.words[first:last + 1]
        if not 2 <= len(words) <= 8:
            return i1, i2
        for size in range(1, len(words)):
            fits = [self._without(words, a, size, found) for a in range(len(words) - size + 1)]
            best = int(np.argmax(fits))
            if fits[best] >= -ENOUGH / 2:
                inside = [i for i in range(i1, i2)
                          if first + best <= self.toks[i].src and self.toks[i].src_end < first + best + size]
                return (inside[0], inside[-1] + 1) if inside else (i1, i2)
        return i1, i2

    def _without(self, words: list, a: int, size: int, found: tuple) -> float:
        _, _, left, right, start, end, own = found
        text = f"{left} {self._marked(words[:a])} {ANYTHING} {self._marked(words[a + size:])} {right}"
        return self.sound.score(text, start, end) - own

    def same_extra(self, i1: int, i2: int, extra: list) -> bool:
        """Did it hear the same unscripted words too, but beside this place?

        With a word said twice ("Monday! He said Monday!") the two listeners can
        be lined up with the script in different ways. What both of them heard
        and the script does not have is a real difference, wherever it landed.
        """
        for g in differences(self.ops, [t.canon for t in self.toks], [t.canon for t in self.heard_toks]):
            beside = g.i2 <= i1 or g.i1 >= i2
            if beside and max(g.i1 - i2, i1 - g.i2) <= 2 and (g.i1, g.i2) != (i1, i2) \
                    and set(extra) & {t.canon for t in self.heard_toks[g.j1:g.j2]}:
                return True
        return False

    def agrees(self, i1: int, i2: int, extra: list = ()) -> bool:
        """`extra` is what the first listener heard in this place."""
        limit = ENOUGH_FOR_A_NAME if self._holds_a_name(i1, i2) else ENOUGH
        return (self.same_words(i1, i2) or self.fit(i1, i2) >= -limit) and not self.same_extra(i1, i2, extra)

    def _holds_a_name(self, i1: int, i2: int) -> bool:
        if i1 >= i2:
            return False
        words = self.words[self.toks[i1].src:self.toks[i2 - 1].src_end + 1]
        return any(len(part) > 3 and part in self.name_words and not is_address(w)
                   for w in words for part in [plain(w).strip(".,!?'\"")])

    def said_there(self, i1: int, i2: int) -> str:
        """What it wrote down around that place, for the report."""
        low = max((self.place[i][1] for i in range(max(0, i1 - FARTHEST), i1) if i in self.place), default=0)
        high = min((self.place[i][0] for i in range(i2, min(len(self.toks), i2 + FARTHEST)) if i in self.place),
                   default=len(self.heard_toks))
        if low >= high:
            return ""
        return " ".join(w.text for w in self.heard[self.heard_toks[low].src:self.heard_toks[high - 1].src_end + 1][:12])
