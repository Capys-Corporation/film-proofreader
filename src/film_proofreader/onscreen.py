"""Check the words in the picture against the script, the names and a dictionary.

The text reader also sees lettering on things inside the picture (a page, a
sign, an app screen), where it often misreads. So spelling, names and prices are
judged only on lettering that behaves like a caption or title: large enough,
level, in one place, read the same way more than once and not cut off. The rest
is counted and listed in one note.
"""

from __future__ import annotations

import re
from dataclasses import replace

from .align import align
from .model import LIKELY_WRONG, NOTE, PLEASE_CHECK, Finding, Picture, span, timestamp
from .spelling import is_run_together, is_word, suggestion
from .text import canon_list, edit_distance, number_words, plain, squash

_CODE = re.compile(r"[^\W\d_]\d|\d[^\W\d_]{2}|\d[^\W\d_]\d")
_WORD = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")
_PRICE = re.compile(r"(?<![A-Za-z0-9])(R|\$|£|€)\s?(\d(?:[\d,]*\d)?(?:\.\d{2})?)(?![\d])")
_ADDRESS = re.compile(r"[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:co\.za|org\.za|com|org|net|io|app|za|uk|dev|shop|store|africa|example)\b")


def fold(text: str) -> str:
    """Make characters that text readers mix up look alike."""
    text = squash(text).replace("rn", "m").replace("vv", "w")
    return text.translate(str.maketrans({"0": "o", "1": "l", "i": "l", "5": "s", "8": "b"}))


def _allowed(key: str) -> int:
    if len(key) < 4:
        return 0
    return 1 if len(key) < 8 else 2


# reading speed for "too brief", in characters a second, and the least time
CHARACTERS_A_SECOND = 20
SHORTEST = 0.8


def placed_like_a_caption(text) -> bool:
    """Large enough, level, in one place, whole, and not one line of a page."""
    return (text.still and text.tilt <= 4.0 and text.height >= 0.022 and text.score >= 0.9
            and not (text.background or text.cut_left or text.cut_right))


def judged(text) -> bool:
    """Lettering whose spelling is worth judging: a caption or title, read well."""
    return placed_like_a_caption(text) and text.agreement >= 0.6 and text.end - text.start >= 0.6


def sure(text) -> bool:
    """Read so clearly that a near miss of your word may be called likely wrong."""
    return (judged(text) and text.end - text.start >= 1.0 and text.agreement >= 0.75
            and text.score >= 0.95 and text.height >= 0.03)


def spoken_at(text, heard: list, script_canon: str = "", share: float = 0.6) -> bool:
    """Is this a subtitle of what the voice says while it shows?"""
    shown = canon_list(text.text)
    if not shown:
        return False
    if not heard:  # no listening was done: the script is the next best thing
        return "".join(shown) in script_canon
    near = [w.text for w in heard if w.end >= text.start - 1.5 and w.start <= text.end + 1.5]
    said = canon_list(" ".join(near))
    matched = sum(op.i2 - op.i1 for op in align(shown, said) if op.kind == "match")
    return matched >= share * len(shown)


def _sits_with(text, other) -> bool:
    """Two lines of about one size, centred on the same spot at different times."""
    if other.start < text.end and text.start < other.end:
        return False
    tall, tall_other = text.box[3] - text.box[1], other.box[3] - other.box[1]
    size = min(tall, tall_other)
    return (size > 0.7 * max(tall, tall_other)
            and abs(text.box[0] + text.box[2] - other.box[0] - other.box[2]) <= size
            and abs(text.box[1] + text.box[3] - other.box[1] - other.box[3]) <= 0.8 * size)


def find_subtitles(texts: list, heard: list) -> list:
    """Subtitles that show over a page, a sign or an app screen are not part of it.

    Such a line is what the voice says at that moment, or it sits exactly where
    three or more other captions of the film sit.
    """
    captions = [t for t in texts if judged(t)]
    out = []
    for text in texts:
        if text.background:
            said = bool(heard) and len(canon_list(text.text)) >= 3 and spoken_at(text, heard)
            in_place = {squash(c.text) for c in captions if _sits_with(text, c)} - {squash(text.text)}
            if said or len(in_place) >= 3:
                text = replace(text, background=False, part_of_page=len(in_place) < 3)
        out.append(text)
    return out


def _picture(text) -> list:
    return [Picture(text.crop, caption=f"on screen {span(text.start, text.end)}")] if text.crop else []


def _finding(text, kind, level, title, detail, evidence, fix) -> Finding:
    return Finding(
        id=kind, level=level, title=title, detail=detail, where=span(text.start, text.end),
        evidence=evidence, howToFix=fix, start=text.start, pictures=_picture(text),
    )


def _script_words(script) -> set:
    if script is None:
        return set()
    out = set()
    for piece in [*script.words, *" ".join(script.screen_lines).split()]:
        out.update(plain(w) for w in _WORD.findall(piece))
    return out


def _with_a_word_stuck_on(candidate: str, keys: list) -> bool:
    """The reader lost the space: "InCalmBaby" is the word "In" and the name, spelt right."""
    for key in keys:
        before, there, after = candidate.partition(key)
        if there and (not before or len(before) > 1 and is_word(before)) \
                and (after in ("", "s") or len(after) > 1 and is_word(after)):
            return True
    return False


def check_names(text, names: list, known: set) -> tuple:
    """Return (findings, words that belong to a name and need no other check)."""
    words = [w for w in re.split(r"[\s|/,;:!?()\[\]\"]+", text.text) if squash(w)]
    used: set = set()
    findings = []
    for name in names:
        keys = name.written_keys()
        if name.address:
            keys = [k.removeprefix("www") for k in keys]
        if not keys:
            continue
        size = 1 if name.address else len(name.text.split())
        exact, near = [], []
        for length in range(max(1, size - 1), size + 2):
            for i in range(len(words) - length + 1):
                candidate = squash("".join(words[i:i + length]))
                if name.address:
                    candidate = candidate.removeprefix("www")
                distance = min(edit_distance(candidate, key, 3) for key in keys)
                if distance == 0:
                    exact.append(set(range(i, i + length)))
                    continue
                key = min(keys, key=lambda k: edit_distance(candidate, k, 3))
                if distance <= _allowed(key) + (1 if name.address else 0):
                    if _with_a_word_stuck_on(candidate, keys) or fold(candidate) == fold(key):
                        exact.append(set(range(i, i + length)))
                    else:
                        near.append((distance, i, i + length))
        for hit in exact:
            used |= hit
        for distance, i, j in sorted(near):
            positions = set(range(i, j))
            if positions & used:
                continue
            used |= positions
            seen = " ".join(words[i:j]).strip(".")
            ordinary = all(is_word(w) or plain(w) in known for w in _WORD.findall(seen)) and len(_WORD.findall(seen)) > 0
            clearly = sure(text) and not ordinary
            what = "address" if name.address else "name"
            findings.append(_finding(
                text,
                f"{what}-misspelt-on-screen",
                LIKELY_WRONG if clearly else PLEASE_CHECK,
                f"The {what} {name.text} looks wrong on screen",
                f"The picture shows something very close to a {what} on your list, but not the same.",
                f'on screen: "{seen}"; expected: "{name.text}"',
                "Correct the lettering. If this spelling is also right, add it after \"also:\" "
                "in the names file.",
            ))
    bad = set()
    for position in used:
        bad.update(plain(w) for w in _WORD.findall(words[position]))
    return findings, bad


def _half_hidden(word: str, text, texts: list) -> bool:
    """The start of a longer word that stands in the same place a moment before or after."""
    size = text.box[3] - text.box[1]
    line = squash(text.text)
    for other in texts:
        if other is text or other.start > text.end + 5 or text.start > other.end + 5:
            continue
        if abs(other.box[0] - text.box[0]) > 0.5 * size or abs(other.box[1] - text.box[1]) > 0.5 * size:
            continue
        longer = squash(other.text)
        if len(longer) > len(line) >= 6 and line.endswith(squash(word)) and longer.startswith(line[:-1]) \
                and not longer.startswith(line):
            return True  # the line goes on behind whatever covers it
        for whole in map(plain, _WORD.findall(other.text)):
            if len(whole) > len(word) >= 4 and whole.startswith(word[:-1]) and is_word(whole):
                return True
    return False


def check_words(text, script_words: set, name_words: set, texts: list = ()) -> list:
    out = []
    # web paths and codes such as "c3efad75" are not words
    written = " ".join(
        t for t in plain(text.text).split()
        if not ("://" in t or _ADDRESS.search(t) and "/" in t or _CODE.search(t))
    )
    stripped = _ADDRESS.sub(" ", written)
    originals = {plain(w): w for w in _WORD.findall(text.text)}
    for lower in _WORD.findall(stripped):
        word = originals.get(lower, lower)
        if len(lower) < 4 or lower in script_words or lower in name_words or is_word(lower):
            continue
        if word.isupper() and len(word) <= 4:
            continue  # an abbreviation
        if re.search(r"(.)\1\1", lower):
            continue  # a pattern in the picture read as letters
        if _half_hidden(lower, text, texts):
            continue  # something slid over the end of the word
        if any(rest in script_words or (len(rest) >= 4 and is_word(rest))
               for edge, rest in ((lower[0], lower[1:]), (lower[-1], lower[:-1])) if edge in "lia" and edge != rest[-1:]):
            continue  # a bar or the edge of a shape read as "l" or "I", or "want a" without its space
        parts = re.findall(r"[A-Z]?[a-z']+|[A-Z]+(?![a-z])", word)
        if len(parts) > 1 and all(is_word(p) for p in parts):
            continue  # WordsRunTogether
        near = sorted(
            s for s in script_words
            if len(s) >= 4 and abs(len(s) - len(lower)) <= 1 and edit_distance(lower, s, 1) == 1
            and fold(lower) != fold(s)
        )
        if near:
            out.append((lower, _finding(
                text, "screen-word-differs-from-script", LIKELY_WRONG if sure(text) else PLEASE_CHECK,
                "A word on screen looks misspelt",
                "It is not a dictionary word and it is one letter away from a word in your script.",
                f'on screen: "{word}"; script: "{near[0]}"',
                "Correct the lettering and export again.",
            )))
            continue
        if is_run_together(lower) or any(fold(lower) == fold(s) for s in script_words):
            continue
        capitals = [w for w in _WORD.findall(text.text) if w[0].isupper()]
        a_name = word.istitle() and (len(capitals) > 1 or not text.text.startswith(word))
        guess = None if a_name else suggestion(lower)
        if guess and fold(guess) != fold(lower):
            out.append((lower, _finding(
                text, "possible-misspelling", PLEASE_CHECK,
                "A word on screen may be misspelt",
                "It is not in the dictionary.",
                f'on screen: "{word}"; did you mean "{guess}"?',
                "Correct it, or add it to the names file if it is a name.",
            )))
        elif not guess:
            out.append((lower, _finding(
                text, "unknown-word-on-screen", NOTE,
                "A word on screen is not in the dictionary",
                "It may be a name, a made-up word or a misreading of the lettering.",
                f'on screen: "{word}"',
                "If it is a name, add it to the names file so that it is checked properly.",
            )))
    return out


def _prices(text: str) -> set:
    out = set()
    for sign, amount in _PRICE.findall(text):
        amount = re.sub(r",(\d\d)$", r".\1", amount).replace(",", "")  # "R 500,00" is R500
        out.add((sign, amount[:-3] if amount.endswith(".00") else amount))
    return out


def _script_prices(script) -> set:
    signs = {"rand": "R", "dollar": "$", "pound": "£", "euro": "€"}
    canon = canon_list(" ".join([*script.words, ".", *script.screen_lines]))
    out = set()
    for i, token in enumerate(canon):
        if token in signs and i and canon[i - 1].isdigit():
            amount = canon[i - 1]
            out.add((signs[token], amount))
            if i + 1 < len(canon) and canon[i + 1].isdigit() and len(canon[i + 1]) == 2:
                out.add((signs[token], f"{amount}.{canon[i + 1]}"))
    return out


def check_prices(text, wanted: set) -> list:
    if not wanted or text.score < 0.9:
        return []
    fixed = re.sub(r"(?<=\d)[oO](?=[\d\s]|$)", "0", text.text)
    out = []
    for sign, amount in sorted(_prices(fixed) - wanted):
        out.append((sign + amount, _finding(
            text, "price-not-in-script", PLEASE_CHECK,
            "A price on screen is not in the script",
            "The script has prices, but not this one.",
            f'on screen: "{sign}{amount}"; script: '
            + ", ".join(sorted(s + a for s, a in wanted)),
            "Check which price is right.",
        )))
    return out


def _runs_on(wanted: str, shown: str, first: bool, last: bool) -> bool:
    """A long number shown in two captions: "four thousand," and then "eight hundred and fifty"."""
    if not (wanted.isdigit() and shown.isdigit() and len(wanted) < 10 and len(shown) < 10):
        return False
    whole, part = number_words(int(wanted)), number_words(int(shown))
    return last and whole.startswith(part + " ") or first and whole.endswith(" " + part)


def check_captions(text, script_canon: list, heard: list = ()) -> list:
    """A caption that nearly matches a line of the script, but not quite."""
    written = text.text.split()
    # a star or a dot in the picture read as a sign
    while written and not squash(written[0]) and written[0] != "&":
        written = written[1:]
    while written and not squash(written[-1]):
        written = written[:-1]
    shown = canon_list(" ".join(written))
    if len(shown) < 4 or not script_canon or text.part_of_page:
        return []
    if heard and spoken_at(text, heard, share=1.0):
        return []  # the caption says what the voice says; speech is compared separately
    size = len(shown)
    best = None
    for start in range(0, max(1, len(script_canon) - size + 2)):
        window = script_canon[start:start + size]
        matches = sum(a == b for a, b in zip(window, shown))
        if best is None or matches > best[0]:
            best = (matches, start, window)
    matches, start, window = best
    if matches == size or matches < max(3, 0.7 * size):
        return []
    ops = align(window, shown)
    swaps = [o for o in ops if o.kind == "sub"]
    if not swaps or len(swaps) > 2 or len(window) != size:
        return []
    pairs = [(window[o.i1], shown[o.j1]) for o in swaps]
    if len(pairs) == 1 and shown[0].isdigit() and pairs[0][1] == shown[0] and not pairs[0][0].isdigit():
        return []  # the number of a step in front of its heading: "7 Hold a message"
    if len(pairs) == 1 and _runs_on(*pairs[0], first=pairs[0][1] == shown[0], last=pairs[0][1] == shown[-1]):
        return []
    # words run together or cut in two by the reader are not differences
    if "".join(window) == "".join(shown) or all(fold(a) == fold(b) for a, b in pairs):
        return []
    real = [(a, b) for a, b in pairs if is_word(b) or b.isdigit()]
    if not real:
        return []  # not a word at all: the spelling check reports that
    return [(text.text, _finding(
        text, "screen-text-differs-from-script", PLEASE_CHECK,
        "A caption does not match the script",
        "The line on screen is nearly the same as a line in the script, but not quite.",
        f'on screen: "{text.text}"; script has "' + " ".join(window) + '"',
        "Make the caption and the script agree, if it is meant to quote the voice.",
    ))]


def check_screen_lines(script, texts: list, reported: set = frozenset()) -> list:
    """Lines the script says should be on screen."""
    out = []
    shown = []
    for text in texts:
        middle = (text.start + text.end) / 2
        together = sorted(
            (t for t in texts if t.start <= middle <= t.end), key=lambda t: (round(t.box[1] / 20), t.box[0])
        )
        shown.append((squash("".join(t.text for t in together)), text))
    for line in script.screen_lines:
        wanted = squash(line)
        if not wanted or any(wanted in joined for joined, _ in shown):
            continue
        best, best_distance = None, 1.0
        for joined, text in shown:
            own = squash(text.text)
            distance = edit_distance(own, wanted) / max(len(own), len(wanted), 1)
            if distance < best_distance:
                best, best_distance = text, distance
        if best is not None and best_distance <= 0.3:
            if id(best) in reported or not judged(best):
                continue  # already a finding, or lettering too unsure to quote
            out.append(_finding(
                best, "screen-text-differs-from-script", PLEASE_CHECK,
                "Text on screen is not as the script asks",
                "A similar line is shown, but it does not read the same.",
                f'on screen: "{best.text}"; script: "{line}"',
                "Correct the lettering, or update the script.",
            ))
        else:
            out.append(Finding(
                id="screen-text-missing", level=PLEASE_CHECK,
                title="A line that should be on screen was not found",
                detail="It may be missing, or in lettering that could not be read.",
                evidence=f'script: "{line}"', howToFix="Watch the film and check for this line.",
                start=0.0,
            ))
    return out


def check_brief(texts: list, known: set, heard: list = (), script_canon: str = "") -> list:
    out = []
    for text in texts:
        words = _WORD.findall(text.text)
        if len(words) < 2 and len(squash(text.text)) < 8:
            continue
        if not placed_like_a_caption(text) or text.score < 0.93:
            continue
        need = max(SHORTEST, len(text.text) / CHARACTERS_A_SECOND)
        length = text.end - text.start
        if length + 0.2 >= need:  # the picture is looked at five times a second
            continue
        if not all(is_word(w) or plain(w) in known for w in words):
            continue  # half a word caught while moving on or off
        if spoken_at(text, list(heard), script_canon):
            continue  # a subtitle: the viewer hears it
        if any(other is not text and squash(other.text) == squash(text.text)
               and other.end - other.start + 0.2 >= need for other in texts):
            continue  # it can be read elsewhere, such as at the start of a film that loops
        if any(
            other is not text and other.end >= text.start - 0.6 and other.start <= text.end + 0.6
            and (squash(text.text) in squash(other.text) or squash(other.text) in squash(text.text)
                 or _same_place(text, other))
            for other in texts
        ):
            continue  # part of an animation or a change of text
        if any(other is not text and other.end >= text.start - 2 and other.start <= text.end + 2
               and other.end - other.start >= length - 0.05 and len(other.text) > len(text.text)
               and _mostly_in(text, other) for other in texts):
            continue  # a piece of a longer line, caught while it moved
        out.append((text, _finding(
            text, "text-too-brief", PLEASE_CHECK,
            "Text is on screen too briefly to read",
            f"It shows for about {length:.1f} s; reading it takes about {need:.1f} s.",
            f'on screen: "{text.text}"',
            "Hold the text on screen for longer.",
        )))
    return out


def _mostly_in(part, whole) -> bool:
    words = [plain(w) for w in _WORD.findall(part.text)]
    there = {plain(w) for w in _WORD.findall(whole.text)}
    return bool(words) and sum(w in there for w in words) >= 0.6 * len(words)


def _same_place(a, b) -> bool:
    width = min(a.box[2], b.box[2]) - max(a.box[0], b.box[0])
    height = min(a.box[3], b.box[3]) - max(a.box[1], b.box[1])
    smaller = min((t.box[2] - t.box[0]) * (t.box[3] - t.box[1]) for t in (a, b))
    return width > 0 and height > 0 and width * height > 0.5 * smaller


def _distinct(pieces: list) -> list:
    """One entry for lettering that was read again and again while it moved."""
    kept: list = []  # (squashed text, last time seen, piece)
    for piece in pieces:
        key = squash(piece.text)
        for entry in kept:
            if piece.start - entry[1] <= 3.0 and (
                key in entry[0] or entry[0] in key
                or edit_distance(key, entry[0]) <= 0.3 * max(len(key), len(entry[0]))
            ):
                entry[1] = max(entry[1], piece.end)
                break
        else:
            kept.append([key, piece.end, piece])
    return [entry[2] for entry in kept]


def _moments(pieces: list) -> str:
    """The stretches of the film where that lettering shows."""
    stretches: list = []
    for piece in pieces:  # in order of appearance
        if stretches and piece.start <= stretches[-1][1] + 2.0:
            stretches[-1][1] = max(stretches[-1][1], piece.end)
        else:
            stretches.append([piece.start, piece.end])
    listed = ", ".join(span(a, b) for a, b in stretches[:8])
    return listed + (f" and {len(stretches) - 8} more" if len(stretches) > 8 else "")


def _not_judged(pieces: list, doubts: list) -> Finding:
    """One note for all the lettering whose spelling was not judged."""
    listed = _moments(pieces)
    where = span(pieces[0].start, max(t.end for t in pieces))
    pieces = _distinct(pieces)
    seen = list(dict.fromkeys(doubts))
    evidence = ", ".join(f'"{w}"' for w in seen[:12])
    if len(seen) > 12:
        evidence += f" and {len(seen) - 12} more"
    one = len(pieces) == 1
    return Finding(
        id="lettering-not-judged", level=NOTE,
        title="Lettering inside the scene was not judged",
        detail=f"{len(pieces)} {'piece' if one else 'pieces'} of small, moving, tilted, "
               f"handwritten or half-hidden lettering {'was' if one else 'were'} not judged for "
               f"spelling, names or prices. Seen at {listed}.",
        where=where,
        evidence=f"looked odd: {evidence}" if evidence else "",
        howToFix="If that lettering matters, read it yourself.", start=pieces[0].start,
        pictures=[p for t in pieces[:3] for p in _picture(t)],
        words=tuple(t.text for t in pieces),
    )


def check(texts: list, script=None, names: list | None = None, heard: list = ()) -> list:
    names = names or []
    heard = list(heard)
    texts = find_subtitles(texts, heard)
    script_words = _script_words(script)
    name_parts = {plain(w) for n in names for v in [n.text, *n.also] for w in _WORD.findall(v)}
    wanted_prices = _script_prices(script) if script else set()
    script_canon = canon_list(" ".join(script.words)) if script else []
    known = script_words | name_parts
    found: list = []
    by_key: dict = {}
    reported: set = set()  # texts that already have a spelling finding
    pieces: list = []  # lettering that is not judged
    doubts: list = []  # what looked odd in it
    unknown: list = []  # (word, finding) for words that may simply be names

    amounts = [(text, _prices(text.text)) for text in texts]

    def in_a_list(text) -> bool:
        """Beside the script's own price it is another offer; one of three or more amounts
        at once, none of them the script's, belongs to an app or a page."""
        there = [found for other, found in amounts
                 if found and other is not text and other.start < text.end and text.start < other.end]
        return any(found & wanted_prices for found in there) or len(set().union(*there, _prices(text.text))) >= 3

    brief = check_brief(texts, known, heard, squash("".join(script_canon)))
    briefed = {id(text) for text, _ in brief}

    def keep(key, finding, text=None):
        if text is not None and finding.level != NOTE:
            reported.add(id(text))
        identity = (finding.id, key)
        if identity in by_key:
            first = by_key[identity]
            if LIKELY_WRONG == finding.level != first.level:
                first.level = finding.level
            return
        by_key[identity] = finding
        found.append(finding)

    for text in sorted(texts, key=lambda t: t.start):
        name_findings, name_words = check_names(text, names, script_words)
        if not judged(text):
            if len(squash(text.text)) >= 3 and id(text) not in briefed:
                pieces.append(text)
                originals = {plain(w): w for w in _WORD.findall(text.text)}
                odd = [originals.get(key, key)
                       for key, _ in [*check_words(text, script_words, name_words | name_parts),
                                      *check_prices(text, wanted_prices)]]
                doubts.extend([text.text] if name_findings else odd)
            continue
        for finding in name_findings:
            keep(finding.evidence, finding, text)
        for key, finding in check_words(text, script_words, name_words | name_parts, texts):
            if finding.level == NOTE:
                unknown.append((key, finding))
            else:
                keep(key, finding, text)
        for key, finding in [] if in_a_list(text) else check_prices(text, wanted_prices):
            keep(key, finding)
        if not name_findings:
            for key, finding in check_captions(text, script_canon, heard):
                keep(key, finding)
    if script:
        for finding in check_screen_lines(script, texts, reported):
            keep(finding.evidence, finding)
    for _, finding in brief:
        keep(finding.evidence, finding)
    if unknown:
        first = unknown[0][1]
        words = list(dict.fromkeys(key for key, _ in unknown))
        first.evidence = "on screen: " + ", ".join(f'"{w}"' for w in words[:20])
        first.__post_init__()
        found.append(first)
    if pieces:
        found.append(_not_judged(pieces, doubts))
    return found
