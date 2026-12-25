"""Compare what was heard with the script and the names."""

from __future__ import annotations

import numpy as np

from .align import align, differences
from .media import SAMPLE_RATE
from .model import LIKELY_WRONG, NOTE, PLEASE_CHECK, Clip, Finding, span, timestamp
from .speech import clip_wav, level_db
from .text import Tok, edit_distance, tokens

MAX_CLIP = 12.0


def _find(sequence: list, part: list) -> list:
    """Start positions of `part` inside `sequence`."""
    size = len(part)
    return [i for i in range(len(sequence) - size + 1) if sequence[i:i + size] == part]


def _use_accepted_forms(toks: list, names: list) -> list:
    """Rewrite every accepted way of saying a name to the name itself."""
    for name in names:
        variants = name.token_variants()
        if not variants:
            continue
        main = variants[0]
        for variant in variants[1:]:
            if variant == main:
                continue
            i = 0
            while i <= len(toks) - len(variant):
                if [t.canon for t in toks[i:i + len(variant)]] == variant:
                    first, last = toks[i].src, toks[i + len(variant) - 1].src_end
                    toks[i:i + len(variant)] = [Tok(c, first, last) for c in main]
                    i += len(main)
                else:
                    i += 1
    return toks


def _name_spans(canon: list, names: list) -> list:
    """(start, end, name) of each place the script says a name."""
    spans = []
    for name in names:
        variants = name.token_variants()
        if not variants:
            continue
        main = variants[0]
        size = len(main)
        for i in _find(canon, main):
            spans.append((i, i + size, name))
        # also when written as one word where the name has two, or the reverse
        joined = "".join(main)
        for i, value in enumerate(canon):
            if value == joined and size > 1:
                spans.append((i, i + 1, name))
    return spans


def _text_of(words: list, toks: list, a: int, b: int) -> str:
    if a >= b:
        return ""
    first, last = toks[a].src, toks[b - 1].src_end
    return " ".join(words[first:last + 1])


def _clip(audio, start, end, caption) -> list:
    if audio is None:
        return []
    end = min(end, start + MAX_CLIP)
    return [Clip(clip_wav(audio, start, end), caption)]


def _is_repeat(extra: list, canon: list, j1: int, j2: int) -> bool:
    """Do the extra words echo the words right before or after them?"""
    size = len(extra)
    before = canon[max(0, j1 - size):j1]
    after = canon[j2:j2 + size]
    return extra == before or extra == after


def cut_at_end(audio: np.ndarray, heard: list) -> bool:
    """The sound stops while somebody is still talking."""
    if audio is None or not heard or audio.size < SAMPLE_RATE // 2:
        return False
    duration = audio.size / SAMPLE_RATE
    if duration - heard[-1].end > 0.12:
        return False
    tail = audio[-int(0.04 * SAMPLE_RATE):]
    first = max(0, int(heard[max(0, len(heard) - 6)].start * SAMPLE_RATE))
    speech = level_db(audio[first:])
    return level_db(tail) > max(-35.0, speech - 12.0)


class Comparison:
    def __init__(self, script, heard: list, names: list, audio=None, relisten=None):
        """`relisten(start, end)` returns words for that stretch, or None."""
        self.script, self.heard, self.names = script, heard, names
        self.audio, self.relisten = audio, relisten
        self.script_toks = _use_accepted_forms(tokens(script.words), names)
        self.heard_toks = _use_accepted_forms(tokens([w.text for w in heard]), names)
        self.s = [t.canon for t in self.script_toks]
        self.h = [t.canon for t in self.heard_toks]
        self.ops = align(self.s, self.h)
        self.end = (audio.size / SAMPLE_RATE) if audio is not None else (heard[-1].end if heard else 0.0)

    # -- times ----------------------------------------------------------
    def _heard_time(self, j1: int, j2: int):
        first = self.heard[self.heard_toks[j1].src].start
        last = self.heard[self.heard_toks[j2 - 1].src_end].end
        return first, max(first, last)

    def _gap_time(self, j1: int):
        """Where something missing from the sound should have been."""
        before = self.heard[self.heard_toks[j1 - 1].src_end].end if j1 > 0 else 0.0
        after = self.heard[self.heard_toks[j1].src].start if j1 < len(self.heard_toks) else self.end
        return before, max(before, after)

    def _probability(self, j1: int, j2: int) -> float:
        if j1 >= j2:
            return 1.0
        words = self.heard[self.heard_toks[j1].src:self.heard_toks[j2 - 1].src_end + 1]
        return min(w.prob for w in words)

    def _whole_sentence(self, i1: int, i2: int) -> bool:
        first, last = self.script_toks[i1].src, self.script_toks[i2 - 1].src_end
        for number in set(self.script.sentence[first:last + 1]):
            indices = self.script.sentence_words(number)
            if len(indices) >= 3 and first <= indices[0] and last >= indices[-1]:
                return True
        return False

    def _heard_on_second_listen(self, i1: int, i2: int, j1: int) -> bool:
        if self.relisten is None:
            return False
        start, end = self._gap_time(j1)
        words = self.relisten(max(0.0, start - 2.0), min(self.end, end + 2.0))
        if not words:
            return False
        again = [t.canon for t in _use_accepted_forms(tokens([w.text for w in words]), self.names)]
        wanted = self.s[i1:i2]
        ops = align(wanted, again)
        found = sum(op.i2 - op.i1 for op in ops if op.kind == "match")
        return found >= max(1, round(0.75 * len(wanted)))

    # -- findings -------------------------------------------------------
    def findings(self) -> list:
        if not self.h:
            return [Finding(
                id="no-speech-heard",
                level=LIKELY_WRONG,
                title="No speech was heard",
                detail="The script has spoken words but none were heard in the film.",
                evidence=f"script: {len(self.script.words)} words",
                howToFix="Check that the voice track is in the export and loud enough to follow.",
                start=0.0,
            )]
        out: list = []
        spans = _name_spans(self.s, self.names)
        groups = differences(self.ops, self.s, self.h)
        tail = len(self.s)
        for group in groups:
            finding = self._describe(group, spans, group.i2 >= tail)
            if finding:
                out.append(finding)
        out.extend(self._cut_off(out))
        out.extend(self._names_to_listen_to(spans, groups))
        return out

    def _describe(self, g, spans, at_end):
        script_part = self.s[g.i1:g.i2]
        heard_part = self.h[g.j1:g.j2]
        written = _text_of(self.script.words, self.script_toks, g.i1, g.i2)
        said = _text_of([w.text for w in self.heard], self.heard_toks, g.j1, g.j2)
        if heard_part:
            start, end = self._heard_time(g.j1, g.j2)
        else:
            start, end = self._gap_time(g.j1)
        touched = [(a, b, n) for a, b, n in spans
                   if (g.i1 < b and a < g.i2) or (g.i1 == g.i2 and a < g.i1 < b)]
        covered = {i for a, b, _ in touched for i in range(a, b)}
        outside = sum(1 for i in range(g.i1, g.i2) if i not in covered)
        # a whole lost line that happens to hold a name is not a question of pronunciation
        names = [n for _, _, n in touched] if outside < 3 else []
        probability = self._probability(g.j1, g.j2)

        def make(kind, level, title, detail, evidence, fix):
            return Finding(
                id=kind, level=level, title=title, detail=detail, where=span(start, end),
                evidence=evidence, howToFix=fix, start=start,
                clips=_clip(self.audio, start, end, f"{timestamp(start)} as recorded"),
            )

        if names:
            name = names[0]
            what = "address" if name.address else "name"
            return make(
                "address-heard-differently" if name.address else "name-heard-differently",
                PLEASE_CHECK,
                f"Please listen: the {what} {name.text}",
                f"The {what} was not heard the way the script has it. Speech recognition often "
                "gets names wrong, so only your ears can decide.",
                f'script: "{written or name.text}"; heard: "{said or "nothing"}"',
                "Listen to the clip. If it is said correctly, add what was heard to the names "
                "file after \"heard:\". If not, record that line again.",
            )

        if not heard_part:
            many = len(script_part) >= 4 or self._whole_sentence(g.i1, g.i2)
            if many and self._heard_on_second_listen(g.i1, g.i2, g.j1):
                return None
            return make(
                "words-missing",
                LIKELY_WRONG if many else PLEASE_CHECK,
                "Words from the script were not heard" if not at_end
                else "The last words of the script were not heard",
                "The script has these words here but they were not heard.",
                f'not heard: "{written}"',
                "Record the line again or put the missing piece back in the edit.",
            )

        if not script_part:
            repeat = _is_repeat(heard_part, self.h, g.j1, g.j2)
            if repeat:
                level = LIKELY_WRONG if len(heard_part) >= 3 and probability >= 0.3 else PLEASE_CHECK
                return make(
                    "words-repeated", level, "Words are said twice",
                    "The same words were heard twice in a row; the script has them once.",
                    f'said again: "{said}"',
                    "Cut the second take out of the edit.",
                )
            mean = np.mean([w.prob for w in
                            self.heard[self.heard_toks[g.j1].src:self.heard_toks[g.j2 - 1].src_end + 1]])
            level = LIKELY_WRONG if len(heard_part) >= 5 and mean >= 0.8 else PLEASE_CHECK
            return make(
                "words-added", level, "Words that are not in the script",
                "These words were heard but are not in the script. Sung words and background "
                "talk can cause this.",
                f'heard: "{said}"',
                "Listen to the clip. Cut the extra words, or add them to the script.",
            )

        big = len(script_part) >= 4 and probability >= 0.5 and (
            edit_distance("".join(script_part), "".join(heard_part))
            > 0.5 * len("".join(script_part))
        )
        if big:
            return make(
                "words-changed", LIKELY_WRONG, "A different line was heard",
                "What was heard here is quite unlike the script.",
                f'script: "{written}"; heard: "{said}"',
                "Record the line as written, or update the script.",
            )
        unsure = probability < 0.5
        return make(
            "word-heard-differently", PLEASE_CHECK,
            "Please listen: heard differently from the script",
            "Speech recognition heard something else here"
            + (" and was not sure of it." if unsure else "."),
            f'script: "{written}"; heard: "{said}"',
            "Listen to the clip. Record the line again only if it really is said differently.",
        )

    def _cut_off(self, earlier: list) -> list:
        if not cut_at_end(self.audio, self.heard):
            return []
        last_heard = self.h[-1]
        # did the end of the script come through?
        matched_end = bool(self.ops) and self.ops[-1].kind == "match"
        last_script = self.s[-1] if self.s else ""
        partial = (
            not matched_end and last_script and len(last_heard) >= 2
            and last_script != last_heard and last_script.startswith(last_heard)
        )
        level = PLEASE_CHECK if matched_end else LIKELY_WRONG
        if partial:
            level = LIKELY_WRONG
        start = max(0.0, self.end - 2.0)
        return [Finding(
            id="ending-cut-off",
            level=level,
            title="The sound is cut off while someone is speaking",
            detail="The film stops in the middle of speech, so the last word may be clipped.",
            where=timestamp(self.end),
            evidence=f'last word heard: "{self.heard[-1].text}"',
            howToFix="Add at least half a second of picture and sound after the last word.",
            start=start,
            clips=_clip(self.audio, start, self.end, "the end of the film"),
        )]

    def _names_to_listen_to(self, spans: list, groups: list) -> list:
        """Names that matched are still worth a listen."""
        heard_ok = []
        for op in self.ops:
            if op.kind != "match":
                continue
            for a, b, name in spans:
                if op.i1 == a:
                    start = self.heard[self.heard_toks[op.j1].src].start
                    heard_ok.append((start, start + 1.2, name))
        if not heard_ok:
            return []
        heard_ok.sort(key=lambda item: item[0])
        clips, shown = [], set()
        for start, end, name in heard_ok:
            if name.text not in shown:
                shown.add(name.text)
                clips += _clip(self.audio, start, end, f"{name.text} at {timestamp(start)}")
        listed = ", ".join(f"{n.text} at {timestamp(s)}" for s, _, n in heard_ok[:8])
        return [Finding(
            id="names-to-listen-to",
            level=NOTE,
            title="No difference heard in the names, but listen to them yourself",
            detail="Recognition can write a mis-said name with the right spelling, so this is "
                   "not proof that it is pronounced correctly.",
            where=timestamp(heard_ok[0][0]),
            evidence=listed,
            howToFix="Play the clips and check the pronunciation by ear.",
            start=heard_ok[0][0],
            clips=clips[:6],
        )]


def names_without_script(heard: list, names: list, audio=None) -> list:
    """With no script, point at words that are close to a name but not equal."""
    toks = _use_accepted_forms(tokens([w.text for w in heard]), names)
    canon = [t.canon for t in toks]
    out = []
    for name in names:
        variants = name.token_variants()
        if not variants:
            continue
        key = "".join(variants[0])
        if len(key) < 4:
            continue
        allowed = 1 if len(key) < 8 else 2
        best_hits: list = []
        for size in range(max(1, len(variants[0]) - 1), len(variants[0]) + 2):
            for i in range(len(canon) - size + 1):
                candidate = "".join(canon[i:i + size])
                distance = edit_distance(candidate, key, allowed)
                if 0 < distance <= allowed:
                    best_hits.append((distance, i, i + size))
        taken: set = set()
        for distance, i, j in sorted(best_hits):
            if taken & set(range(i, j)):
                continue
            if any("".join(canon[k:m]) == key for k in range(max(0, i - 1), i + 2)
                   for m in range(j - 1, j + 2) if 0 <= k < m <= len(canon)):
                continue  # the right name is there, the window was just off by a word
            taken |= set(range(i, j))
            start = heard[toks[i].src].start
            end = heard[toks[j - 1].src_end].end
            said = " ".join(w.text for w in heard[toks[i].src:toks[j - 1].src_end + 1])
            out.append(Finding(
                id="address-heard-differently" if name.address else "name-heard-differently",
                level=PLEASE_CHECK,
                title=f"Please listen: something like {name.text}",
                detail="What was heard is close to a name on your list but not the same. Only "
                       "your ears can decide.",
                where=span(start, end),
                evidence=f'heard: "{said}"',
                howToFix="Listen to the clip. If it is correct, add it after \"heard:\" in the "
                         "names file.",
                start=start,
                clips=_clip(audio, start, end, f"{timestamp(start)} as recorded"),
            ))
    return out
