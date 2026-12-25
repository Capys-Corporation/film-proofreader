"""Check the words in the picture against the script, the names and a dictionary.

Fancy lettering, small text and busy backgrounds are misread now and then, so
only a clear, steady reading that is a near miss of a word you gave is called
likely wrong. Everything else is "please check".
"""

from __future__ import annotations

import re
from dataclasses import replace

from .align import align
from .model import LIKELY_WRONG, NOTE, PLEASE_CHECK, Finding, Picture, span
from .spelling import is_run_together, is_word, suggestion
from .text import canon_list, edit_distance, plain, squash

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


def steady(text) -> bool:
    return text.score >= 0.9 and text.agreement >= 0.6 and (text.readings >= 2 or text.end - text.start >= 0.8)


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
                    if candidate in (key + "s", "the" + key) or fold(candidate) == fold(key):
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
            sure = steady(text) and not ordinary
            what = "address" if name.address else "name"
            findings.append(_finding(
                text,
                f"{what}-misspelt-on-screen",
                LIKELY_WRONG if sure else PLEASE_CHECK,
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


def check_words(text, script_words: set, name_words: set) -> list:
    out = []
    stripped = _ADDRESS.sub(" ", plain(text.text))
    originals = {plain(w): w for w in _WORD.findall(text.text)}
    for lower in _WORD.findall(stripped):
        word = originals.get(lower, lower)
        if len(lower) < 4 or lower in script_words or lower in name_words or is_word(lower):
            continue
        if word.isupper() and len(word) <= 4:
            continue  # an abbreviation
        parts = re.findall(r"[A-Z]?[a-z']+|[A-Z]+(?![a-z])", word)
        if len(parts) > 1 and all(is_word(p) for p in parts):
            continue  # WordsRunTogether
        near = sorted(
            s for s in script_words
            if len(s) >= 4 and abs(len(s) - len(lower)) <= 1 and edit_distance(lower, s, 1) == 1
            and fold(lower) != fold(s)
        )
        if near:
            sure = steady(text) and text.score >= 0.93
            out.append((lower, _finding(
                text, "screen-word-differs-from-script", LIKELY_WRONG if sure else PLEASE_CHECK,
                "A word on screen looks misspelt",
                "It is not a dictionary word and it is one letter away from a word in your script.",
                f'on screen: "{word}"; script: "{near[0]}"',
                "Correct the lettering and export again.",
            )))
            continue
        if is_run_together(lower) or any(fold(lower) == fold(s) for s in script_words):
            continue
        if not steady(text) or text.height < 0.018:
            continue  # too faint or small to judge
        guess = suggestion(lower)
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
        amount = amount.replace(",", "")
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
    if not wanted or not steady(text):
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


def check_captions(text, script_canon: list) -> list:
    """A caption that nearly matches a line of the script, but not quite."""
    shown = canon_list(text.text)
    if len(shown) < 4 or not steady(text) or not script_canon:
        return []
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
            if id(best) in reported:
                continue  # its spelling is already a finding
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


def check_brief(texts: list, known: set, spoken: str = "") -> list:
    out = []
    for text in texts:
        # pages inside the picture are not captions, and a caption of the voice is heard
        if text.background or (spoken and squash(text.text) in spoken):
            continue
        words = _WORD.findall(text.text)
        if len(words) < 2 and len(squash(text.text)) < 8:
            continue
        if text.score < 0.93 or text.height < 0.022:
            continue
        need = max(0.7, 0.22 * len(words) + 0.2)
        length = text.end - text.start
        if length >= need:
            continue
        if not all(is_word(w) or plain(w) in known for w in words):
            continue  # half a word caught while moving on or off
        if any(
            other is not text and other.end >= text.start - 0.7 and other.start <= text.end + 0.7
            and (squash(text.text) in squash(other.text) or squash(other.text) in squash(text.text))
            for other in texts
        ):
            continue
        out.append(_finding(
            text, "text-too-brief", PLEASE_CHECK,
            "Text is on screen too briefly to read",
            f"It shows for about {length:.1f} s; reading it takes about {need:.1f} s.",
            f'on screen: "{text.text}"',
            "Hold the text on screen for longer.",
        ))
    return out


def _whole_words(text):
    """The text without a first or last word that the edge of the picture may cut."""
    words = text.text.split()
    words = words[1 if text.cut_left else 0:len(words) - (1 if text.cut_right else 0)]
    return replace(text, text=" ".join(words))


def _odd_words(odd: dict) -> Finding:
    texts = sorted((t for _, t in odd.values()), key=lambda t: t.start)
    words = [word for word, _ in odd.values()]
    shown = ", ".join(f'"{w}"' for w in words[:12])
    if len(words) > 12:
        shown += f" and {len(words) - 12} more"
    return Finding(
        id="odd-words-in-dense-text", level=NOTE,
        title="Odd words in a picture full of text",
        detail="Where the picture holds a page or a screen full of text, words are often misread, "
               "so these are not listed one by one.",
        where=span(texts[0].start, max(t.end for t in texts)),
        evidence=shown, howToFix="If that text matters, read it yourself.", start=texts[0].start,
        pictures=[p for t in texts[:3] for p in _picture(t)],
    )


def check(texts: list, script=None, names: list | None = None) -> list:
    names = names or []
    script_words = _script_words(script)
    name_parts = {plain(w) for n in names for v in [n.text, *n.also] for w in _WORD.findall(v)}
    wanted_prices = _script_prices(script) if script else set()
    script_canon = canon_list(" ".join(script.words)) if script else []
    found: list = []
    by_key: dict = {}
    odd: dict = {}  # doubts about words on pages inside the picture

    reported: set = set()  # texts that already have a spelling finding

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

    for text in texts:
        name_findings, name_words = check_names(text, names, script_words)
        for finding in name_findings:
            if text.background and finding.level == LIKELY_WRONG:
                finding.level = PLEASE_CHECK
            keep(finding.evidence, finding, text)
        whole = _whole_words(text)
        words = check_words(whole, script_words, name_words | name_parts)
        prices = check_prices(whole, wanted_prices)
        if text.background:
            originals = {plain(w): w for w in _WORD.findall(text.text)}
            for key, _ in [*words, *prices]:
                odd.setdefault(key, (originals.get(key, key), text))
            continue
        for key, finding in words:
            keep(key, finding, text)
        for key, finding in prices:
            keep(key, finding)
        if not name_findings and not text.cut_left and not text.cut_right:
            for key, finding in check_captions(text, script_canon):
                keep(key, finding)
    if script:
        for finding in check_screen_lines(script, texts, reported):
            keep(finding.evidence, finding)
    spoken = squash(" ".join(script.words)) if script else ""
    for finding in check_brief(texts, script_words | name_parts, spoken):
        keep(finding.evidence, finding)
    if odd:
        found.append(_odd_words(odd))
    return found
