"""A second listener, asked one narrow question: do these words fit this sound?

The first listener (Whisper) writes down whole words and fills gaps from the
words around them, so it drops short words and turns a name it never met into
words it knows. The second one is a small acoustic model (NVIDIA Parakeet, its
CTC layer) that gives, for every 0.08 s, how likely each piece of a word is.
It is never shown the script or the names either.

Where the first listener disagrees with the script, those numbers answer a
question that both answers can be held against: put between the same
neighbouring words, do the script's words explain the sound nearly as well as
the best reading of any kind? That is the likelihood-ratio test of utterance
verification against a filler ("anything at all"), worked out on the best CTC
path; compare segmentation-free "goodness of pronunciation" (arXiv 2507.16838). A word that is not in the sound costs a lot;
the right word spelt another way ("Capis") costs little.
"""

from __future__ import annotations

import re

import numpy as np

from .media import SAMPLE_RATE
from .speech import Word

STEP = 0.08  # seconds for one row
ANYTHING = "*"
LOOSE = "~"  # in front of a word whose spelling the listener cannot know: a name
SPACE = "\u2581"
_MEL, _FFT, _HOP, _WINDOW = 80, 512, 160, 400

# The same sound written another way, and what that costs (natural logarithm).
_SOUNDS_LIKE = {
    "c": {"k": 0.0, "s": 1.0}, "k": {"c": 0.0, "q": 0.5}, "q": {"k": 0.0, "c": 0.0},
    "s": {"c": 1.0, "z": 0.5}, "z": {"s": 0.5}, "y": {"i": 0.3, "e": 0.7}, "j": {"g": 0.3},
    "i": {"y": 0.3, "e": 0.7}, "e": {"i": 0.7, "a": 1.0, "y": 0.7}, "a": {"e": 1.0, "o": 1.0, "u": 1.0},
    "o": {"a": 1.0, "u": 0.7}, "u": {"o": 0.7, "a": 1.0}, "v": {"f": 0.7}, "f": {"v": 1.0},
}
for _one in "aeiou":
    for _other in "aeiou":
        if _one != _other:
            _SOUNDS_LIKE[_one].setdefault(_other, 1.5)
_SKIP = {SPACE: 2.0, "h": 1.0, "'": 0.5}
_MOST = 3.0  # no piece may cost more than this


class SecondListener:
    def __init__(self, folder: str = "", threads: int = 0):
        import onnxruntime

        from . import models

        folder = folder or str(models.ensure_second())
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        if threads:
            options.intra_op_num_threads = threads
        self.session = onnxruntime.InferenceSession(
            f"{folder}/model.int8.onnx", options, providers=["CPUExecutionProvider"])
        with open(f"{folder}/tokens.txt", encoding="utf-8") as handle:
            self.pieces = [line.rsplit(" ", 1)[0] for line in handle.read().splitlines() if line.strip()]

    def listen(self, audio: np.ndarray, size: float = 24.0, side: float = 2.0) -> "Sound":
        hop = int(STEP * SAMPLE_RATE)
        side = int(side * SAMPLE_RATE)
        audio = np.asarray(audio, dtype=np.float64)
        names = [item.name for item in self.session.get_inputs()]
        out = []
        for at, until in _pieces(audio, int(size * SAMPLE_RATE), hop):
            first, last = max(0, at - side), min(audio.size, until + side)
            sheet = features(audio[first:last])
            raw = self.session.run(None, {names[0]: sheet.T[None],
                                          names[1]: np.array([len(sheet)], np.int64)})[0][0].astype(np.float64)
            raw -= raw.max(axis=1, keepdims=True)
            rows = raw - np.log(np.exp(raw).sum(axis=1, keepdims=True))
            count = -(-(until - at) // hop)
            rows = rows[(at - first) // hop:][:count]
            if len(rows) < count:
                rows = np.concatenate([rows, np.repeat(rows[-1:], count - len(rows), axis=0)])
            out.append(rows)
        return Sound(np.concatenate(out) if out else np.zeros((0, len(self.pieces))), self.pieces)


def _pieces(audio: np.ndarray, size: int, hop: int) -> list:
    """(from, to) of pieces of at most `size`, cut where it is quietest."""
    out, at = [], 0
    while audio.size - at > size:
        blocks = audio[at + size * 3 // 4 // hop * hop:at + size // hop * hop].reshape(-1, hop)
        quiet = int(np.argmin((blocks ** 2).sum(axis=1)))
        until = at + size * 3 // 4 // hop * hop + quiet * hop
        out.append((at, until))
        at = until
    if at < audio.size:
        out.append((at, audio.size))
    return out


def _mel_bank() -> np.ndarray:
    """The usual 80 triangular filters on the Slaney mel scale, up to 8 kHz."""
    slope, knee = 200 / 3, 1000.0
    per_log = np.log(6.4) / 27
    top = knee / slope + np.log(8000 / knee) / per_log
    marks = np.linspace(0, top, _MEL + 2)
    edges = np.where(marks < knee / slope, marks * slope, knee * np.exp(per_log * (marks - knee / slope)))
    bins = np.linspace(0, SAMPLE_RATE / 2, _FFT // 2 + 1)
    low, middle, high = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    rise, fall = (bins - low) / (middle - low), (high - bins) / (high - middle)
    return np.maximum(0, np.minimum(rise, fall)) * 2 / (high - low)


def features(audio: np.ndarray) -> np.ndarray:
    """What the model was trained on: normalised log mel energies, one row for 0.01 s."""
    if audio.size < SAMPLE_RATE // 2:
        audio = np.pad(audio, (0, SAMPLE_RATE // 2 - audio.size))
    audio = np.concatenate([audio[:1], audio[1:] - 0.97 * audio[:-1]])
    audio = np.pad(audio, _FFT // 2)
    window = np.zeros(_FFT)
    edge = (_FFT - _WINDOW) // 2
    window[edge:edge + _WINDOW] = np.hanning(_WINDOW)
    frames = np.lib.stride_tricks.sliding_window_view(audio, _FFT)[::_HOP] * window
    power = np.abs(np.fft.rfft(frames, _FFT)) ** 2
    logs = np.log(power @ _mel_bank().T + 2.0 ** -24)
    return ((logs - logs.mean(axis=0)) / (logs.std(axis=0, ddof=1) + 1e-5)).astype(np.float32)


class Sound:
    """How likely each piece of a word is at each moment of the sound track."""

    def __init__(self, rows: np.ndarray, pieces: list):
        self.rows, self.pieces = rows, pieces
        self.blank = len(pieces) - 1
        # capitals and small letters are one; marks such as "," say nothing
        kinds: dict = {}
        silent = [self.blank]
        for number, piece in enumerate(pieces[:-1]):
            plain = piece.lower().replace("\u2019", "'")
            if re.fullmatch(f"{SPACE}?[a-z']+|{SPACE}", plain):
                kinds.setdefault(plain, []).append(number)
            elif not re.search(r"[^\W_]", plain.replace("<unk>", "")):
                silent.append(number)
        self.kinds = list(kinds)
        chance = np.exp(rows)
        self.chance = np.stack([chance[:, numbers].sum(axis=1) for numbers in kinds.values()]
                               or [np.zeros(len(rows))], axis=1)
        self.silence = chance[:, silent].sum(axis=1)
        self.best = np.maximum(self.chance.max(axis=1), self.silence)
        self.trie: dict = {}
        for number, kind in enumerate(self.kinds):
            node = self.trie
            for letter in kind:
                node = node.setdefault(letter, {})
            node[""] = number

    def words(self) -> list:
        """What this listener writes down by itself, with times."""
        best = self.rows.argmax(axis=1) if len(self.rows) else np.zeros(0, int)
        out: list = []
        for i, piece in enumerate(best):
            if piece == self.blank:
                continue
            text, start, end = self.pieces[piece], i * STEP, (i + 1) * STEP
            sure = float(np.exp(self.rows[i, piece]))
            if i and best[i - 1] == piece:
                out[-1].end = end
            elif text.startswith(SPACE) or not out:
                out.append(Word(text.replace(SPACE, ""), start, end, sure))
            else:
                out[-1] = Word(out[-1].text + text, out[-1].start, end, min(out[-1].prob, sure))
        return [w for w in out if w.text]

    def _arcs(self, text: str) -> tuple:
        """The text without marks, and (from, to, kind, cost) of every piece that can spell a part."""
        found: dict = {}
        loose = set()  # the places where another spelling of the sound will do
        clean = ""
        for word in re.findall(f"[{ANYTHING}]|{SPACE}{LOOSE}?[a-z']+", text):
            bare = word.replace(LOOSE, "")
            if bare != word:
                loose.update(range(len(clean), len(clean) + len(bare)))
            clean += bare
        text = clean

        def walk(node, start, at, cost):
            if "" in node and (at > start or cost > 0):  # a piece may be all silent letters
                key = (start, at, node[""])
                found[key] = min(cost, found.get(key, 99.0))
            if at == len(text) or text[at] == ANYTHING:
                return
            letter = text[at]
            if at in loose and letter != SPACE:  # a name can be written as several words: "I'm a piano"
                if "'" in node and cost + 0.3 <= _MOST:
                    walk(node["'"], start, at, cost + 0.3)
                if node is self.trie and SPACE in node:  # cost is 0 here
                    walk(node[SPACE], start, at, cost + 1.0)
                # letters that add no sound: "stock" for "stok", "lebokha" for "leboka", "Lerrato"
                # (not the h of "chat", "ship" or "phone": there it makes another sound)
                quiet = {"h": 1.0} if not at or text[at - 1] not in "csp" else {}
                silent = {**quiet, **({"c": 0.3} if letter == "k" else {}),
                          **({text[at - 1]: 0.5} if at and text[at - 1] != SPACE else {})}
                for extra, price in silent.items():
                    if extra in node and extra != letter and cost + price <= _MOST:
                        walk(node[extra], start, at, cost + price)
            # "tuba" and "tuber" are one sound where the last r is not said
            last = at + 1 == len(text) or text[at + 1] in (SPACE, ANYTHING)
            if last and letter == "a" and at > 1 and "r" in node.get("e", {}) and cost + 0.5 <= _MOST:
                walk(node["e"]["r"], start, at + 1, cost + 0.5)
            if text[at:at + 2] == "er" and (at + 2 == len(text) or text[at + 2] in (SPACE, ANYTHING)) \
                    and "a" in node and cost + 0.5 <= _MOST:
                walk(node["a"], start, at + 2, cost + 0.5)
            others = _SOUNDS_LIKE.get(letter, {}).items() if at in loose else ()
            for other, price in ((letter, 0.0), *others):
                if other in node and cost + price <= _MOST:
                    walk(node[other], start, at + 1, cost + price)
            skip = _SKIP.get(letter) if at in loose or letter == SPACE else None
            if letter == "h" and at and text[at - 1] in "csp":
                skip = None
            if at in loose and letter == "g" and text[at + 1:at + 2] == "h":
                skip = 0.5  # "high"
            if at in loose and at and text[at - 1] == letter:
                skip = 1.0
            if skip is not None and cost + skip <= _MOST and at > start:
                walk(node, start, at + 1, cost + skip)

        for start in range(len(text)):
            walk(self.trie, start, start, 0.0)
        return text, [(a, b, kind, cost) for (a, b, kind), cost in found.items()]

    def score(self, text: str, start: float, end: float) -> float:
        """log P(text | sound) on the best path, less that of the best reading of any kind.

        0 is perfect; every unit below it makes the text e times less likely.

        "*" in the text stands for anything at all, or nothing; "~" goes in front of
        a word that may be spelt another way, such as a name.
        """
        first = max(0, int(start / STEP))
        last = max(first + 1, min(len(self.rows), int(np.ceil(end / STEP))))
        text = re.sub(r"[^a-z' *~]", " ", text.lower())
        text = "".join(w if w == ANYTHING else SPACE + w for w in text.split())
        if not len(self.rows[first:last]):
            return -np.inf
        text, spelt = self._arcs(text)
        size = len(text)
        stars = [i for i, letter in enumerate(text) if letter == ANYTHING]
        arcs = [*spelt, *((i, i + 1, -1 - i, 0.0) for i in stars)]
        arcs.sort(key=lambda arc: arc[1])
        begin = np.array([arc[0] for arc in arcs], dtype=int)
        kind = np.array([arc[2] for arc in arcs], dtype=int)
        price = np.array([arc[3] for arc in arcs])
        # for every place in the text, the pieces that end there
        ending: list = [[n for n, arc in enumerate(arcs) if arc[1] == place] for place in range(size + 1)]
        for i in stars:  # "anything" may also be nothing
            ending[i + 1] = ending[i + 1] + ending[i]
        nothing = len(arcs)  # stands for "no such piece", never likely
        widest = max([len(e) for e in ending] + [1])
        at_place = np.array([e + [nothing] * (widest - len(e)) for e in ending])
        earlier = [[n for n in ending[arc[0]] if arcs[n][2] != arc[2]] for arc in arcs]
        widest = max([len(e) for e in earlier] + [1])
        before = np.array([e + [nothing] * (widest - len(e)) for e in earlier]).reshape(len(arcs), widest)

        best = self.best[first:last]
        with np.errstate(divide="ignore"):
            emit = np.log(self.chance[first:last][:, np.maximum(kind, 0)] / best[:, None])
            silence = np.log(self.silence[first:last] / best)
        emit[:, kind < 0] = 0.0  # the best reading of any kind is 0 in every row

        rest = np.full(size + 1, -np.inf)
        rest[0] = 0.0
        pieces = np.full(len(arcs) + 1, -np.inf)
        for t in range(len(best)):
            enter = rest.copy()
            for i in stars:
                enter[i + 1] = max(enter[i + 1], enter[i])
            came = np.maximum(enter[begin], pieces[before].max(axis=1)) - price
            rest = np.maximum(enter, pieces[at_place].max(axis=1)) + silence[t]
            pieces[:-1] = np.maximum(pieces[:-1], came) + emit[t]
        done = max(rest[size], pieces[at_place[size]].max())
        if size and text[-1] == ANYTHING:
            done = max(done, rest[size - 1])
        return float(done)
