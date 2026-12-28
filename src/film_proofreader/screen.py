"""Read the words in the picture.

Frames are looked at several times a second, but text is only read when the
picture has changed. Readings of the same text in the same place are merged, and
the most common reading wins: a reader's slip differs from frame to frame, a
real typing mistake stays the same.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from . import media as media_tools
from .text import edit_distance, squash

SAMPLE_FPS = 5.0
MIN_GAP = 0.4  # seconds between two readings while the picture keeps moving
MAX_GAP = 1.6  # read again even if nothing seems to change
MIN_SCORE = 0.6
# this many pieces of text at once is a page or a screen full of text, where
# only lettering clearly taller than the rest is taken to be a caption
DENSE = 7
HEADLINE = 1.4  # times the usual height


@dataclass
class Box:
    text: str
    score: float
    x1: float
    y1: float
    x2: float
    y2: float
    angle: float = 0.0  # degrees the line of lettering leans

    @property
    def height(self) -> float:
        return self.y2 - self.y1


@dataclass
class ScreenText:
    text: str
    start: float
    end: float
    score: float
    height: float  # as a share of the picture height
    readings: int
    agreement: float  # share of readings that gave exactly this text
    box: tuple = (0, 0, 0, 0)
    crop: bytes = b""
    background: bool = False  # one of many lines of a page inside the picture
    part_of_page: bool = False  # shown on such a page, but the voice says about the same
    cut_left: bool = False  # touches the edge, so its first word may be cut off
    cut_right: bool = False
    still: bool = True  # it stays where it is, at one size
    tilt: float = 0.0  # degrees it leans


def _spread(values: list) -> float:
    """How far apart the values are, forgiving one odd reading."""
    values = sorted(values)
    if len(values) > 3:
        middle = values[len(values) // 2]
        values.remove(max(values, key=lambda v: abs(v - middle)))
    return values[-1] - values[0]


def stays_still(boxes: list) -> bool:
    """A caption or title holds its place; lettering on a thing in the scene moves with it."""
    if len(boxes) < 2:
        return True
    height = float(np.median([b.height for b in boxes])) or 1.0
    # text that types or wipes itself on keeps one edge, or its middle, in place
    across = min(
        _spread([b.x1 for b in boxes]), _spread([b.x2 for b in boxes]),
        _spread([(b.x1 + b.x2) / 2 for b in boxes]),
    )
    down = _spread([(b.y1 + b.y2) / 2 for b in boxes])
    grows = _spread([b.height for b in boxes])
    return across <= 0.6 * height and down <= 0.35 * height and grows <= 0.3 * height


def overlap(a: Box, b: Box) -> float:
    w = min(a.x2, b.x2) - max(a.x1, b.x1)
    h = min(a.y2, b.y2) - max(a.y1, b.y1)
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    smaller = min((a.x2 - a.x1) * a.height, (b.x2 - b.x1) * b.height)
    return inter / smaller if smaller else 0.0


def similarity(a: str, b: str) -> float:
    a, b = squash(a), squash(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return max(0.7, min(len(a), len(b)) / max(len(a), len(b)))
    return 1 - edit_distance(a, b) / max(len(a), len(b))


@dataclass
class Track:
    first: float
    last: float  # time of the last frame that showed it
    readings: list = field(default_factory=list)  # (box, time, crop)
    open: bool = True

    @property
    def box(self) -> Box:
        return self.readings[-1][0]


def consensus(readings: list) -> tuple:
    """(text, score, agreement) from several readings of one piece of text."""
    weights: Counter = Counter()
    for box in readings:
        weights[box.text] += box.score ** 4
    longest = max(len(squash(t)) for t in weights)
    # a text that is still being typed or wiped on gives short readings first
    full = {t: w for t, w in weights.items() if len(squash(t)) >= 0.85 * longest}
    best = max(full, key=lambda t: (full[t], t.count(" ")))
    same = [b for b in readings if squash(b.text) == squash(best)]
    spaced = Counter(b.text for b in same)
    best = max(spaced, key=lambda t: (t.count(" "), spaced[t]))
    return best, max(b.score for b in same), len(same) / len(readings)


class Merger:
    def __init__(self):
        self.tracks: list = []

    def add(self, time: float, boxes: list, crops: list) -> None:
        live = [t for t in self.tracks if t.open]
        taken: set = set()
        usual = float(np.median([b.height for b in boxes])) if len(boxes) >= DENSE else 0.0
        for box, crop in zip(boxes, crops):
            background = box.height < HEADLINE * usual
            best, best_value = None, 0.0
            for i, track in enumerate(live):
                if i in taken:
                    continue
                place = overlap(box, track.box)
                if place < 0.45:
                    continue
                like = similarity(box.text, track.box.text)
                if like < 0.6:
                    continue
                if place + like > best_value:
                    best, best_value = i, place + like
            if best is None:
                self.tracks.append(Track(time, time, [(box, time, crop, background)]))
            else:
                taken.add(best)
                live[best].last = time
                live[best].readings.append((box, time, crop, background))
        for i, track in enumerate(live):
            if i not in taken:
                track.open = False
                track.gone = time

    def seen(self, time: float) -> None:
        """A frame that looks the same as the last one read."""
        for track in self.tracks:
            if track.open:
                track.last = time

    def texts(self, frame_height: int, step: float, frame_width: int = 0) -> list:
        out = []
        for track in self.tracks:
            boxes = [r[0] for r in track.readings]
            text, score, agreement = consensus(boxes)
            gone = getattr(track, "gone", None)
            # it vanished somewhere between the last frame that had it and the next one
            end = (track.last + gone) / 2 if gone else track.last + step
            pick = max(
                (r for r in track.readings if squash(r[0].text) == squash(text)),
                key=lambda r: r[0].score,
            )
            height = float(np.median([b.height for b in boxes])) / frame_height
            box = pick[0]
            left = bool(frame_width) and box.x1 <= 0.01 * frame_width
            right = bool(frame_width) and box.x2 >= 0.99 * frame_width
            out.append(ScreenText(
                text=text, start=track.first, end=max(end, track.first + step), score=score,
                height=height, readings=len(boxes), agreement=agreement,
                box=(box.x1, box.y1, box.x2, box.y2), crop=pick[2],
                background=2 * sum(r[3] for r in track.readings) > len(boxes),
                cut_left=left and not right,  # touching both sides is a full-width title
                cut_right=right and not left,
                still=stays_still(boxes),
                tilt=float(np.median([abs(b.angle) for b in boxes])),
            ))
        return drop_fragments(out)


def drop_fragments(texts: list) -> list:
    """Remove half-typed or half-hidden versions of a text that follows or precedes."""
    texts = sorted(texts, key=lambda t: (t.start, t.box[1]))
    keep = []
    for short in texts:
        key = squash(short.text)
        absorbed = False
        for long in texts:
            if long is short:
                continue
            other = squash(long.text)
            if len(other) < len(key) or (len(other) == len(key) and long.end - long.start <= short.end - short.start):
                continue
            near = short.start <= long.end + 0.8 and long.start <= short.end + 0.8
            a = Box("", 0, *short.box)
            b = Box("", 0, *long.box)
            if near and overlap(a, b) > 0.5 and similarity(short.text, long.text) >= 0.7 \
                    and (key in other or short.end - short.start < 0.5 * (long.end - long.start)):
                long.start = min(long.start, short.start)
                long.end = max(long.end, short.end)
                absorbed = True
                break
        if not absorbed:
            keep.append(short)
    return keep


class Reader:
    def __init__(self):
        from rapidocr import RapidOCR

        self.engine = RapidOCR(params={"Global.log_level": "error"})

    def boxes(self, picture: np.ndarray) -> list:
        result = self.engine(picture)
        if result is None or result.boxes is None or result.txts is None:
            return []
        found = []
        for points, text, score in zip(result.boxes, result.txts, result.scores):
            points = np.asarray(points, dtype=float)
            text = str(text).strip()
            if text and score >= MIN_SCORE:
                along = points[1] - points[0]  # the top edge, left to right
                angle = float(np.degrees(np.arctan2(along[1], along[0])))
                found.append(Box(text, float(score), float(points[:, 0].min()),
                                 float(points[:, 1].min()), float(points[:, 0].max()),
                                 float(points[:, 1].max()), angle))
        return found


def _small(picture: np.ndarray) -> np.ndarray:
    """A quarter-size grey copy for spotting changes."""
    grey = picture[..., 1].astype(np.int16)
    h, w = grey.shape
    h, w = h // 4 * 4, w // 4 * 4
    return grey[:h, :w].reshape(h // 4, 4, w // 4, 4).mean(axis=(1, 3))


def changed(before: np.ndarray, after: np.ndarray) -> bool:
    """Has some small part of the picture changed a lot?"""
    diff = np.abs(after - before) > 40
    h, w = diff.shape
    cell = 8
    h, w = h // cell * cell, w // cell * cell
    if not h or not w:
        return bool(diff.mean() > 0.01)
    cells = diff[:h, :w].reshape(h // cell, cell, w // cell, cell).mean(axis=(1, 3))
    return int((cells > 0.12).sum()) >= 2


def _crop(picture: np.ndarray, box: Box) -> bytes:
    import cv2

    pad = int(box.height * 0.6) + 4
    h, w = picture.shape[:2]
    part = picture[max(0, int(box.y1) - pad):min(h, int(box.y2) + pad),
                   max(0, int(box.x1) - pad):min(w, int(box.x2) + pad)]
    if part.shape[1] > 640:
        scale = 640 / part.shape[1]
        part = cv2.resize(part, (640, max(1, int(part.shape[0] * scale))), interpolation=cv2.INTER_AREA)
    ok, data = cv2.imencode(".jpg", part, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return data.tobytes() if ok else b""


def read_screen(path: str, width: int, height: int, reader=None, progress=None) -> tuple:
    """Return (texts, number of frames read)."""
    reader = reader or Reader()
    out_w, out_h = media_tools.frame_size(width, height)
    merger = Merger()
    step = 1 / SAMPLE_FPS
    last_small = None
    last_read = -99.0
    reads = 0
    for time, picture in media_tools.read_frames(path, out_w, out_h, SAMPLE_FPS):
        small = _small(picture)
        differs = last_small is None or changed(last_small, small)
        gap = time - last_read
        if (differs and gap >= MIN_GAP - 1e-6) or gap >= MAX_GAP:
            boxes = reader.boxes(picture)
            merger.add(time, boxes, [_crop(picture, b) for b in boxes])
            last_small, last_read = small, time
            reads += 1
            if progress:
                progress(f"reading the screen, {time:.0f} s")
        elif not differs:
            merger.seen(time)
    return merger.texts(out_h, step, out_w), reads
