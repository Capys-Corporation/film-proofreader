"""Compare what was heard with the script and the names."""

from __future__ import annotations

import re
from dataclasses import replace

import numpy as np

from .align import align, differences
from .media import SAMPLE_RATE
from .model import LIKELY_WRONG, NOTE, PLEASE_CHECK, Clip, Finding, span, timestamp
from .second import SecondOpinion
from .speech import clip_wav, level_db
from .text import Tok, canon_list, edit_distance, tokens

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


def _peel_repeat(g, canon: list) -> list:
    """A line said twice right beside a misheard word is two things, not one changed line."""
    script, extra = g.i2 - g.i1, g.j2 - g.j1
    if not script:
        return [g]
    for size in range(extra - 1, 2, -1):
        if canon[g.j1:g.j1 + size] == canon[max(0, g.j1 - size):g.j1]:
            return [replace(g, i2=g.i1, j2=g.j1 + size), replace(g, j1=g.j1 + size)]
        if canon[g.j2 - size:g.j2] == canon[g.j2:g.j2 + size]:
            return [replace(g, j2=g.j2 - size), replace(g, i1=g.i2, j1=g.j2 - size)]
    return [g]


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


# words that carry little on their own; a recogniser drops and swaps them often
COMMON = frozenset("""
a an the and or but so then than that this these those they them their there you your we our us
he she it its his her me my i is am are was were be been do does did have has had will would can
could should to of in on for with from by as if just well oh yes no not now here some what who how
when where why hi hey very too also all any one more out up off let get got go
""".split())
# parts of numbers, prices and addresses are never brushed aside
KEPT = frozenset("dot at slash point percent rand dollar pound euro cent cents".split())
SMALL_SOUNDS = frozenset("""
oh ow ah ooh aah uh um er eh hmm ha hey ag aw ouch wow whoa yo ugh phew
eish sho yoh haibo hayibo jislaaik aikona
""".split())
INTERJECTIONS = frozenset("oh ow ah ooh uh um er hmm ha hey so well".split())


def _sound(word: str) -> str:
    """A rough key for how a word sounds."""
    word = re.sub(r"c(?=[aoukrl]|$)|ck|q", "k", word.replace("ph", "f"))
    word = re.sub(r"(.)\1+", r"\1", word)
    return word[:1] + re.sub(r"[aeiouy]", "", word[1:])


def sounds_alike(a: list, b: list) -> bool:
    if not a or not b or len(a) > 2 or len(b) > 2:
        return False
    x, y = "".join(a), "".join(b)
    if len(x) > 14 or len(y) > 14:
        return False
    if _sound(x) == _sound(y):
        return True
    return max(len(x), len(y)) >= 5 and x[:2] == y[:2] and edit_distance(x, y, 2) <= 2


def _is_small(script_part: list, heard_part: list) -> bool:
    """One short common word, or words that sound the same."""
    both = [*script_part, *heard_part]
    if any(w in KEPT or any(c.isdigit() for c in w) for w in both):
        return False
    if ("not" in both or "no" in both) and max(len(script_part), len(heard_part)) > 1:
        return False
    short = lambda w: len(w) <= 3 or w in COMMON
    if len(script_part) <= 1 and len(heard_part) <= 1:
        nearly = len(both) == 2 and max(map(len, both)) <= 5 and edit_distance(*both, 2) <= 2 \
            and both[0][:1] == both[1][:1]
        return all(short(w) for w in both) or nearly or sounds_alike(script_part, heard_part)
    if not heard_part or not script_part:
        return len(both) <= 2 and all(w in INTERJECTIONS for w in both)
    return sounds_alike(script_part, heard_part)


def soften_by_captions(findings: list, texts: list) -> None:
    """Words the captions show, but the recogniser did not hear, may well be spoken."""
    for finding in findings:
        if finding.id not in ("words-missing", "words-changed") or not finding.words:
            continue
        near = [t for t in texts if t.start <= finding.start + 5 and t.end >= finding.start - 3]
        shown = set(canon_list(" ".join(t.text for t in near)))
        if sum(w in shown for w in finding.words) >= 0.5 * len(finding.words):
            if finding.level == LIKELY_WRONG:
                finding.level = PLEASE_CHECK
            finding.detail += (" The captions on screen show some or all of these words, so the "
                               "speech model may simply have missed them: listen.")


def _once_for_each_name(findings: list) -> list:
    """A name heard differently several times is one question, not several."""
    out: list = []
    first: dict = {}
    times: dict = {}
    for finding in findings:
        key = finding.title if finding.id.endswith("-heard-differently") \
            and "Please listen: the " in finding.title else None
        if key is None or key not in first:
            out.append(finding)
            if key is not None:
                first[key], times[key] = finding, 1
            continue
        kept = first[key]
        times[key] += 1
        kept.evidence = f"{kept.evidence}; at {finding.where}: {finding.evidence}"
        kept.clips = [*kept.clips, *finding.clips][:6]
        kept.where = f"{kept.where.split(' to ')[0]} to {finding.where.split(' to ')[-1]}"
    for key, finding in first.items():
        if times[key] > 1:
            finding.detail += f" Heard differently {times[key]} times."
            finding.__post_init__()
    return out


class Comparison:
    def __init__(self, script, heard: list, names: list, audio=None, relisten=None, sound=None):
        """`relisten(start, end)` returns words for that stretch, or None.

        `sound` is what the second listener made of the film (fit.Sound).
        """
        self.script, self.names = script, names
        self.audio, self.relisten = audio, relisten
        self.script_toks = _use_accepted_forms(tokens(script.words), names)
        self.s = [t.canon for t in self.script_toks]
        self.second = SecondOpinion(script.words, self.script_toks, names, sound,
                                    lambda toks: _use_accepted_forms(toks, names)) if sound is not None else None
        self.settled = 0  # differences that the second listener settled for the script
        self._line_up(heard)
        # script words that the first listener wrote down, before anything is taken over
        self.first_had = {i for op in self.ops if op.kind == "match" for i in range(op.i1, op.i2)}
        self.end = (audio.size / SAMPLE_RATE) if audio is not None else (heard[-1].end if heard else 0.0)

    def _line_up(self, heard: list) -> None:
        self.heard = heard
        self.heard_toks = _use_accepted_forms(tokens([w.text for w in heard]), self.names)
        self.h = [t.canon for t in self.heard_toks]
        self.ops = align(self.s, self.h)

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

    # -- a second listener and a second listen --------------------------
    def _take_over(self) -> None:
        """Where the first listener lost the thread and the second did not, use the second's words.

        Unscripted words come along with the others, so a difference inside such a
        passage is still found.
        """
        tried: set = set()
        for _ in range(12):
            for g in differences(self.ops, self.s, self.h):
                key = (g.i1, g.i2)
                if g.i2 - g.i1 < 3 or key in tried:
                    continue
                tried.add(key)
                found = self.second.passage(g.i1, g.i2)
                if not found or found[2] <= sum(w in self.h[g.j1:g.j2] for w in self.s[g.i1:g.i2]):
                    continue
                i1, i2, _, words = found
                places = {i: op for op in self.ops if op.kind == "match" for i in range(op.i1, op.i2)}
                if (i1 > 0 and i1 - 1 not in places) or (i2 < len(self.s) and i2 not in places):
                    continue
                first = self.heard_toks[places[i1 - 1].j2 - 1].src_end + 1 if i1 > 0 else 0
                last = self.heard_toks[places[i2].j1].src if i2 < len(self.s) else len(self.heard)
                self._line_up([*self.heard[:first], *words, *self.heard[last:]])
                break
            else:
                return

    def _listen_again(self) -> None:
        """Listen once more where whole lines are missing, and add what is heard there.

        The words are added, not just counted, so a difference inside such a
        passage is still found.
        """
        tried: set = set()
        for _ in range(6):
            for g in differences(self.ops, self.s, self.h):
                key = (g.i1, g.i2)
                if g.j1 != g.j2 or key in tried:
                    continue
                if g.i2 - g.i1 < 4 and not self._whole_sentence(g.i1, g.i2):
                    continue
                tried.add(key)
                words = self.second.heard_there(g.i1, g.i2) if self.second else []
                if not words and self.relisten is not None:
                    words = self._second_listen(g.i1, g.i2, g.j1)
                if words:
                    at = self.heard_toks[g.j1].src if g.j1 < len(self.heard_toks) else len(self.heard)
                    self._line_up([*self.heard[:at], *words, *self.heard[at:]])
                    break
            else:
                return

    def _second_listen(self, i1: int, i2: int, j1: int) -> list:
        """The words heard there, from the first to the last that the script has.

        What comes before and after is left out: it is either already known, or
        one of the phrases a recogniser makes up in music and silence.
        """
        start, end = self._gap_time(j1)
        words = self.relisten(max(0.0, start - 2.0), min(self.end, end + 2.0))
        if not words:
            return []
        again = _use_accepted_forms(tokens([w.text for w in words]), self.names)
        wanted = self.s[i1:i2]
        matches = [op for op in align(wanted, [t.canon for t in again]) if op.kind == "match"]
        found = sum(op.i2 - op.i1 for op in matches)
        if not found:
            return []
        first, last = matches[0].j1, matches[-1].j2 - 1
        most = found >= round(0.75 * len(wanted))
        a_good_part = found >= max(4, 0.4 * len(wanted)) and found >= 0.6 * (last - first + 1)
        if not (most or a_good_part):
            return []
        out = []
        for word in words[again[first].src:again[last].src_end + 1]:
            begins = min(max(word.start, start), end)
            out.append(replace(word, start=begins, end=min(max(word.end, begins), end)))
        return out

    # -- findings -------------------------------------------------------
    def findings(self) -> list:
        if not self.h and self.second is not None and self.second.share >= 0.3:
            self._line_up(self.second.heard)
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
        if self.second is not None:
            self._take_over()
        if self.relisten is not None or self.second is not None:
            self._listen_again()
        out: list = []
        spans = _name_spans(self.s, self.names)
        groups = differences(self.ops, self.s, self.h)
        tail = len(self.s)
        matched = sum(op.i2 - op.i1 for op in self.ops if op.kind == "match")
        if len(self.s) >= 4 and matched < 0.3 * len(self.s):
            if self.second is None or self.second.share < 0.3:
                return [self._not_followed()]
            # the second listener followed it: take its words as the ones to compare
            self._line_up(self.second.heard)
            groups = differences(self.ops, self.s, self.h)
        self.small: list = []  # (start, end, what differs)
        self.sounds: list = []  # the same for "hey" and "ooh"
        for group in [part for g in groups for part in _peel_repeat(g, self.h)]:
            if self.second is not None and (self._first_had_it(group) or self.second.agrees(
                    group.i1, group.i2, self.h[group.j1:group.j2])):
                self.settled += 1
                continue
            group = self._narrowed(group)
            finding = self._describe(group, spans, group.i2 >= tail)
            if finding:
                out.append(finding)
        out = _once_for_each_name(out)
        if self.small:
            out.append(self._small_ones())
        if self.sounds:
            out.append(Finding(
                id="small-sounds", level=NOTE, title="Small sounds were heard differently",
                detail="Speech models often leave out sounds such as \"hey\" and \"ooh\", so this is not "
                       "taken for a difference.",
                where=span(self.sounds[0][0], self.sounds[-1][1]),
                evidence="; ".join(f"{what} at {timestamp(at)}" for at, _, what in self.sounds),
                howToFix="Listen if one of them matters.", start=self.sounds[0][0],
            ))
        out.extend(self._cut_off(out))
        out.extend(self._names_to_listen_to(spans, groups))
        return out

    def _first_had_it(self, g) -> bool:
        """In a passage taken from the second listener: did the first write the script's words?"""
        return g.i1 < g.i2 and g.j2 - g.j1 <= g.i2 - g.i1 and all(i in self.first_had for i in range(g.i1, g.i2))

    def _narrowed(self, g):
        """Leave out the words at either side that the second listener did find."""
        if self.second is None or g.i2 - g.i1 != g.j2 - g.j1:
            return g  # which heard words belong to which is only clear when they are as many
        i1, i2 = self.second.narrow(g.i1, g.i2)
        for i in [*range(g.i1, i1), *range(i2, g.i2)]:
            said, wanted = self.h[g.j1 + i - g.i1], self.s[i]
            if edit_distance(said, wanted, 9) > len(wanted) / 2:
                return g  # other words were heard there, and the report must show them
        return replace(g, i1=i1, i2=i2, j1=g.j1 + i1 - g.i1, j2=g.j2 - (g.i2 - i2))

    def _not_followed(self) -> Finding:
        return Finding(
            id="sound-does-not-follow-script", level=PLEASE_CHECK,
            title="The sound does not follow this script",
            detail="Very little of the script was heard, so its lines were not compared one by "
                   "one. If they are captions that nobody says, that is expected.",
            evidence='heard: "' + " ".join(w.text for w in self.heard[:30]) + '"',
            howToFix="If these lines are captions, start each with SCREEN:. If they should be "
                     "spoken, check the sound track.",
            start=0.0,
        )

    def _small_ones(self) -> Finding:
        items = self.small
        return Finding(
            id="small-speech-differences", level=PLEASE_CHECK,
            title="A few single words differ",
            detail="Each is one short word, or words that sound alike. Speech recognition gets "
                   "these wrong more often than a voice does.",
            where=span(items[0][0], items[-1][1]),
            evidence="; ".join(f"{what} at {timestamp(start)}" for start, _, what in items),
            howToFix="Play the clips; record a line again only if the word is really wrong.",
            start=items[0][0],
            clips=[c for start, end, what in items[:8]
                   for c in _clip(self.audio, start, end, f"{timestamp(start)}: {what}")],
        )

    def _anchored(self, g) -> bool:
        """Do three words just before and after agree, or is this the start or end?"""
        before = sum(op.i2 - op.i1 for op in self.ops
                     if op.kind == "match" and g.i1 - 6 <= op.i1 and op.i2 <= g.i1)
        after = sum(op.i2 - op.i1 for op in self.ops
                    if op.kind == "match" and g.i2 <= op.i1 and op.i2 <= g.i2 + 6)
        return (before >= min(3, g.i1)) and (after >= min(3, len(self.s) - g.i2))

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
        # a brand inside its own web address is one question: the address
        names = [n for _, _, n in sorted(touched, key=lambda t: t[0] - t[1])] if outside < 3 else []
        probability = self._probability(g.j1, g.j2)

        def make(kind, level, title, detail, evidence, fix):
            if level == LIKELY_WRONG and not self._anchored(g):
                level = PLEASE_CHECK  # too much around it differs to be sure
            return Finding(
                words=tuple(script_part),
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

        repeated = not script_part and _is_repeat(heard_part, self.h, g.j1, g.j2)
        # a model that never met "Eish!" writes some other short word
        if all(w in SMALL_SOUNDS for w in script_part or heard_part) and len(heard_part) <= max(1, len(script_part)):
            self.sounds.append((start, end, f'"{written or said}"'))
            return None
        if _is_small(script_part, heard_part) and not (repeated and len(heard_part) > 1):
            if not heard_part:
                what = f'"{written}" not heard'
            elif not script_part:
                what = f'"{said}" added'
            else:
                what = f'"{written}" heard as "{said}"'
            self.small.append((start, end, what))
            return None

        if not heard_part:
            many = len(script_part) >= 4 or self._whole_sentence(g.i1, g.i2)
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
        title = "Please listen: heard differently from the script"
        detail = "Speech recognition heard something else here" + (" and was not sure of it." if unsure else ".")
        if self.second is not None:
            other = self.second.said_there(g.i1, g.i2)
            if set(canon_list(other)) & set(heard_part):
                detail = "Two speech models heard something else here, and they agree on at least part of it."
            else:
                title = "Please listen: hard to hear"
                detail = ("Two speech models listened here. Neither found the script's words and they do not "
                          f'agree with each other (the second heard "{other or "nothing"}"), so the words may '
                          "be right but unclear.")
        return make(
            "word-heard-differently", PLEASE_CHECK, title, detail,
            f'script: "{written}"; heard: "{said}"',
            "Listen to the clip. Record the line again only if it really is said differently.",
        )

    def _cut_off(self, earlier: list) -> list:
        if not cut_at_end(self.audio, self.heard):
            return []
        if self.second is not None and any(self.heard[-1] is w for w in self.second.heard):
            return []  # its times are too rough to tell a cut from a word that ends with the film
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
