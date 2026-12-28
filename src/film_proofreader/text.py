"""Turn script words and heard words into comparable tokens.

Both sides go through exactly the same steps, so "R20", "twenty rand" and
"20 rand" meet in the middle, and so do "colour" and "color".
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}
SCALES = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
ORDINALS = {
    "first": "one", "second": "two", "third": "three", "fourth": "four",
    "fifth": "five", "sixth": "six", "seventh": "seven", "eighth": "eight",
    "ninth": "nine", "tenth": "ten", "eleventh": "eleven", "twelfth": "twelve",
    "thirteenth": "thirteen", "fourteenth": "fourteen", "fifteenth": "fifteen",
    "sixteenth": "sixteen", "seventeenth": "seventeen", "eighteenth": "eighteen",
    "nineteenth": "nineteen", "twentieth": "twenty", "thirtieth": "thirty",
    "hundredth": "hundred", "thousandth": "thousand",
}

CONTRACTIONS = {
    "aren't": "are not", "can't": "can not", "cannot": "can not",
    "couldn't": "could not", "didn't": "did not", "doesn't": "does not",
    "don't": "do not", "hadn't": "had not", "hasn't": "has not",
    "haven't": "have not", "he'd": "he would", "he'll": "he will",
    "he's": "he is", "here's": "here is", "how's": "how is", "i'd": "i would",
    "i'll": "i will", "i'm": "i am", "i've": "i have", "isn't": "is not",
    "it'll": "it will", "it's": "it is", "let's": "let us",
    "she'd": "she would", "she'll": "she will", "she's": "she is",
    "shouldn't": "should not", "that'll": "that will", "that's": "that is",
    "there's": "there is", "they'd": "they would", "they'll": "they will",
    "they're": "they are", "they've": "they have", "wasn't": "was not",
    "we'd": "we would", "we'll": "we will", "we're": "we are",
    "we've": "we have", "weren't": "were not", "what's": "what is",
    "where's": "where is", "who's": "who is", "won't": "will not",
    "wouldn't": "would not", "you'd": "you would", "you'll": "you will",
    "you're": "you are", "you've": "you have", "gonna": "going to",
    "wanna": "want to", "gotta": "got to", "alright": "all right",
}
SHORTENINGS = {
    "okay": "ok", "mr": "mister", "mrs": "missus", "dr": "doctor",
    "vs": "versus", "rands": "rand", "dollars": "dollar", "pounds": "pound",
    "euros": "euro", "percentage": "percent",
}
FILLERS = {"um", "uh", "erm", "er", "mm", "hmm", "mhm"}
# "Shhh!", "Psst", "Brrr": sounds that no speech model writes down as a word
_NOISE = re.compile(r"s+h+|p+s+t+|h+m+|m{2,}|b+r{2,}|g+r{2,}|z{2,}|t+s+k+|p+f+t*")

# Words that sound the same cannot be told apart by listening.
SOUND_ALIKES = {
    "too": "to", "buy": "by", "bye": "by", "know": "no", "knew": "new",
    "write": "right", "sea": "see", "hear": "here", "their": "there", "hay": "hey",
    "whether": "weather", "hour": "our", "witch": "which", "won": "1",
    "sun": "son", "ate": "8", "fore": "for", "whole": "hole",
}

# British and South African spellings, mapped to one form. Prefix match, so
# "colour" also covers "colourful" and "coloured".
SPELLING_STEMS = [
    ("colour", "color"), ("flavour", "flavor"), ("favour", "favor"),
    ("neighbour", "neighbor"), ("honour", "honor"), ("labour", "labor"),
    ("harbour", "harbor"), ("humour", "humor"), ("rumour", "rumor"),
    ("vapour", "vapor"), ("behaviour", "behavior"), ("savour", "savor"),
    ("odour", "odor"), ("armour", "armor"), ("theatre", "theater"),
    ("litre", "liter"), ("fibre", "fiber"), ("catalogue", "catalog"),
    ("dialogue", "dialog"), ("programme", "program"), ("jewellery", "jewelry"),
    ("aluminium", "aluminum"), ("moustache", "mustache"), ("pyjama", "pajama"),
    ("sceptic", "skeptic"), ("travell", "travel"), ("cancell", "cancel"),
    ("modell", "model"), ("labell", "label"), ("fuell", "fuel"),
    ("levell", "level"), ("signall", "signal"),
]
SPELLING_WORDS = {
    "centre": "center", "centres": "centers", "centred": "centered",
    "metre": "meter", "metres": "meters", "kilometre": "kilometer",
    "kilometres": "kilometers", "centimetre": "centimeter",
    "centimetres": "centimeters", "millimetre": "millimeter",
    "millimetres": "millimeters", "cheque": "check", "cheques": "checks",
    "tyre": "tire", "tyres": "tires", "grey": "gray", "licence": "license",
    "licences": "licenses", "practise": "practice", "defence": "defense",
    "offence": "offense", "mum": "mom", "mums": "moms", "enrol": "enroll",
    "cosy": "cozy", "draught": "draft", "storey": "story", "kerb": "curb",
    "plough": "plow", "ageing": "aging", "judgement": "judgment",
    "acknowledgement": "acknowledgment", "aeroplane": "airplane", "aeroplanes": "airplanes",
    "spelt": "spelled", "learnt": "learned", "burnt": "burned", "dreamt": "dreamed", "leapt": "leaped",
    "dialler": "dialer", "diallers": "dialers", "yoghurt": "yogurt", "doughnut": "donut",
}
_ISE = re.compile(r"(?<=[a-z]{3})([iy])s(e|es|ed|ing|er|ers|ation|ations)$")

CURRENCY = {"$": "dollar", "£": "pound", "€": "euro"}

_DOMAIN = re.compile(
    r"^(?:https?://)?(?:[a-z0-9-]+\.)+(?:[a-z]{2,24})(?:/[^\s]*)?$"
)
_EMAIL = re.compile(r"^[a-z0-9._+-]+@(?:[a-z0-9-]+\.)+[a-z]{2,24}$")


@dataclass
class Tok:
    canon: str
    src: int  # index of the first source word
    src_end: int  # index of the last source word


def plain(text: str) -> str:
    """Lower case, straight quotes, no accents."""
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u02bc", "'")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def join_big_numbers(text: str) -> str:
    """'R1 500' or '1 000 000' written with spaces becomes one number."""
    pattern = re.compile(r"(?<![\d.,])(\d{1,3})((?:[ \u00a0\u202f]\d{3})+)(?![\d])")
    return pattern.sub(lambda m: m.group(1) + re.sub(r"\D", "", m.group(2)), text)


def is_address(text: str) -> bool:
    cleaned = plain(text).strip(" \t.,;:!?\"'()[]")
    return bool(_DOMAIN.match(cleaned) or _EMAIL.match(cleaned))


def _number_parts(number: str) -> list:
    """'19.99' -> ['19', 'point', '99'], '1,500' -> ['1500']."""
    number = re.sub(r",(?=\d{3}(?!\d))", "", number)
    if "." in number or "," in number:
        whole, _, rest = number.replace(",", ".").partition(".")
        return [whole, "point", rest] if rest else [whole]
    return [number]


def _price(amount: str, unit: str) -> list:
    amount = re.sub(r",(?=\d{3}(?!\d))", "", amount)
    whole, _, cents = amount.replace(",", ".").partition(".")
    out = [whole, unit]
    if cents and cents.strip("0"):
        out.append(cents)
    return out


def split_word(word: str) -> list:
    """One written or heard word -> a list of plain parts."""
    raw = plain(word).strip()
    # a recogniser can write the end of an address as a word of its own: ".za"
    if re.match(r"\.(?:co|za|com|org|net|io|africa|app|dev|uk|example)(?![a-z0-9])", raw):
        return ["dot", *split_word(raw[1:])]
    raw = raw.strip(" \t\n\"()[]{}<>*_~`|\u201c\u201d\u00ab\u00bb\u2026")
    raw = raw.rstrip(".,;:!?'-\u2013\u2014").lstrip(".,;:!?'-\u2013\u2014")
    if not raw:
        return [w] if (w := {"&": "and", "%": "percent", "+": "plus"}.get(plain(word).strip())) else []

    if raw == "r" and word.strip().startswith("R"):
        return ["<rand>"]

    if _EMAIL.match(raw):
        user, _, domain = raw.partition("@")
        return split_word(user) + ["at"] + split_word(domain) if "." in domain else [raw]

    if _DOMAIN.match(raw):
        raw = re.sub(r"^https?://", "", raw)
        host, *path = raw.split("/")
        out: list = []
        for i, label in enumerate(host.split(".")):
            if i:
                out.append("dot")
            out.extend(p for p in label.split("-") if p)
        for segment in path:
            if segment:
                out.append("slash")
                out.extend(split_word(segment))
        return out

    money = re.match(r"^r(\d[\d,]*(?:\.\d{1,2})?)(.*)$", raw)
    if money and not money.group(2)[:1].isalpha():
        return _price(money.group(1), "rand") + (split_word(money.group(2)) if money.group(2) else [])
    money = re.match(r"^([$£€])(\d[\d,]*(?:\.\d{1,2})?)(.*)$", raw)
    if money:
        rest = split_word(money.group(3)) if money.group(3) else []
        return _price(money.group(2), CURRENCY[money.group(1)]) + rest

    if raw in CONTRACTIONS:
        return CONTRACTIONS[raw].split()

    ordinal = re.match(r"^(\d+)(?:st|nd|rd|th)$", raw)
    if ordinal:
        return [ordinal.group(1)]

    if re.match(r"^\d[\d,.]*$", raw):
        return _number_parts(raw.rstrip(".,"))

    raw = raw.replace("&", " and ").replace("%", " percent ").replace("@", " at ")
    raw = raw.replace("+", " plus ")
    pieces = [p for p in re.split(r"[\s\-\u2010-\u2015/.,:;!?]+", raw) if p]
    if len(pieces) != 1 or pieces[0] != raw:
        out = []
        for piece in pieces:
            out.extend(split_word(piece))
        return out

    raw = raw.replace("'", "")
    if not raw:
        return []
    # "20th", "4x4", "mp3": keep letters and digits together.
    return [raw]


def _expand(words: list) -> list:
    """List of (part, source index)."""
    parts = []
    for index, word in enumerate(words):
        for part in split_word(word):
            part = SHORTENINGS.get(part, part)
            for piece in CONTRACTIONS.get(part, part).split():
                if piece not in FILLERS and not _NOISE.fullmatch(piece):
                    parts.append((piece, index))
    # "R" on its own followed by a number is the rand sign.
    fixed: list = []
    i = 0
    while i < len(parts):
        part, index = parts[i]
        if part == "<rand>":
            if i + 1 < len(parts) and parts[i + 1][0].isdigit():
                fixed.append(parts[i + 1])
                fixed.append(("rand", index))
                i += 2
                continue
            part = "r"
        fixed.append((part, index))
        i += 1
    # "per cent" -> "percent"
    merged: list = []
    for part, index in fixed:
        if part == "cent" and merged and merged[-1][0] == "per":
            merged[-1] = ("percent", merged[-1][1])
            continue
        merged.append((part, index))
    # "R3 million" is said "three million rand": the unit goes after the scale.
    for i in range(1, len(merged) - 1):
        unit, after = merged[i], merged[i + 1]
        if unit[0] in ("rand", "dollar", "pound", "euro") and merged[i - 1][0].isdigit() \
                and (after[0] in SCALES or after[0] == "hundred"):
            merged[i], merged[i + 1] = after, unit
    return merged


def _is_number_word(word: str) -> bool:
    return word in UNITS or word in TENS or word in SCALES or word == "hundred"


def _combine_numbers(parts: list) -> list:
    """Number words to digits. Returns (text, first source, last source)."""
    out: list = []
    total = current = 0
    active = False
    first = last = 0
    previous = ""  # kind of the last number word: unit, teen, tens, hundred, scale

    def flush():
        nonlocal total, current, active, previous
        if active:
            out.append((str(total + current), first, last))
        total = current = 0
        active = False
        previous = ""

    i = 0
    count = len(parts)
    while i < count:
        word, index = parts[i]
        nxt = parts[i + 1][0] if i + 1 < count else ""
        word_as_number = word
        if word in ORDINALS:
            word_as_number = ORDINALS[word]
        if word_as_number == "a" and (nxt == "hundred" or nxt in SCALES):
            i += 1
            continue
        if word == "and" and active and previous in ("hundred", "scale") and (nxt in UNITS or nxt in TENS or nxt in ORDINALS):
            i += 1
            continue
        if word.isdigit() and len(word) <= 3 and (nxt in SCALES or nxt == "hundred"):
            flush()
            current, first, last, active, previous = int(word), index, index, True, "teen"
            i += 1
            continue
        if not _is_number_word(word_as_number):
            flush()
            out.append((word, index, index))
            i += 1
            continue

        if word_as_number in UNITS:
            value = UNITS[word_as_number]
            kind = "teen" if value >= 10 else "unit"
            fits = (
                not active
                or previous in ("hundred", "scale")
                or (previous == "tens" and kind == "unit" and value > 0)
            )
            if not fits:
                flush()
            current += value
        elif word_as_number in TENS:
            if active and previous not in ("hundred", "scale"):
                flush()
            current += TENS[word_as_number]
            kind = "tens"
        elif word_as_number == "hundred":
            if active and previous not in ("unit", "teen", "tens", "scale"):
                flush()
            current = (current or 1) * 100
            kind = "hundred"
        else:
            total += (current or 1) * SCALES[word_as_number]
            current = 0
            kind = "scale"
        if not active:
            first = index
            active = True
        last = index
        previous = kind
        i += 1
    flush()
    return out


def canon_word(word: str) -> str:
    if word.isdigit():
        return word
    if word in SPELLING_WORDS:
        word = SPELLING_WORDS[word]
    else:
        for british, american in SPELLING_STEMS:
            if word.startswith(british):
                word = american + word[len(british):]
                break
        word = _ISE.sub(lambda m: m.group(1) + "z" + m.group(2), word)
    return SOUND_ALIKES.get(word, word)


def tokens(words: list) -> list:
    """Source words -> comparable tokens that remember where they came from."""
    combined = _combine_numbers(_expand(words))
    out: list = []
    for i, (value, first, last) in enumerate(combined):
        if value in ("oh", "o"):
            # "oh" is a nought inside a number that is read out digit by digit
            after = [c[0] for c in combined[i + 1:i + 3]]
            digits_follow = len(after) == 2 and all(a.isdigit() or a in ("oh", "o") for a in after)
            if (out and out[-1].canon.isdigit()) or digits_follow:
                value = "0"
        value = canon_word(value)
        if value.isdigit() and out and out[-1].canon.isdigit() and len(out[-1].canon) < 40:
            out[-1] = Tok(out[-1].canon + value, out[-1].src, last)
            continue
        out.append(Tok(value, first, last))
    return out


def canon_list(text: str) -> list:
    return [t.canon for t in tokens(join_big_numbers(text).split())]


def squash(text: str) -> str:
    """Letters and digits only, for comparing names however they are spaced."""
    return "".join(c for c in plain(text) if c.isalnum())


def edit_distance(a: str, b: str, limit: int = 99) -> int:
    """Damerau-Levenshtein (a swap of neighbours counts as one)."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    two_back: list = []
    previous = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        row = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            row[j] = min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                row[j] = min(row[j], two_back[j - 2] + 1)
        two_back, previous = previous, row
    return previous[-1]


_ONES = list(UNITS)
_TENS = {value: word for word, value in TENS.items()}


def number_words(number: int) -> str:
    """20 -> "twenty", 4850 -> "four thousand eight hundred and fifty"."""
    if number < 20:
        return _ONES[number]
    if number < 100:
        return _TENS[number // 10 * 10] + (f" {_ONES[number % 10]}" if number % 10 else "")
    for size, name in ((1_000_000, "million"), (1_000, "thousand"), (100, "hundred")):
        if number >= size:
            break
    if number >= 1_000_000_000:
        return " ".join(_ONES[int(c)] for c in str(number))
    head, rest = divmod(number, size)
    joint = " and " if 0 < rest < 100 else " "
    return f"{number_words(head)} {name}" + (joint + number_words(rest) if rest else "")


def _aloud(word: str) -> list:
    """The ways one written word may be said, in plain letters."""
    bare = word.strip(" \t\n\"'()[]{}<>*_~`|.,;:!?\u201c\u201d\u2018\u2019\u2026-\u2013\u2014")
    if any(c.isdigit() for c in bare) or any(c in bare for c in "&%@+$£€"):
        ways = [" ".join(number_words(int(p)) if p.isdigit() else p for p in canon_list(word))]
        year = re.fullmatch(r"(1[1-9]|20)(\d\d)", bare)
        if year and year.group(2) != "00":
            ways.append(f"{number_words(int(year.group(1)))} {number_words(int(year.group(2)))}")
        return ways
    if is_address(bare):
        parts = re.sub(r"^https?://", "", plain(bare)).replace("/", " slash ").replace("@", " at ")
        ways = []
        for ending in ("z a", "zed a", "z"):  # South African addresses; the last "a" is often swallowed
            for dot in (" dot ", " "):
                said = parts.replace("-", " ").replace(".", dot)
                ways.append(" ".join(re.sub(r"\bza\b", ending, said).split()))
        return list(dict.fromkeys(ways))
    if len(bare) <= 4 and bare.isupper() and bare.isalpha() and (len(bare) == 2 or not re.search("[AEIOU]", bare)):
        return [" ".join(bare.lower()), bare.lower()]  # an abbreviation: letter by letter, or as a word
    text = re.sub(r"[^a-z']+", " ", plain(bare)).strip()
    return [text] if text else []


def said_aloud(words: list, most: int = 6) -> list:
    """Written words -> the ways they may be said, in plain letters, likeliest first."""
    ways = [""]
    for word in words:
        options = _aloud(word)
        if options:
            ways = [f"{way} {option}".strip() for option in options for way in ways][:most]
    return ways
