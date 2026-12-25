"""Is the file whole? Every frame, all the sound, and the bytes themselves."""

from __future__ import annotations

import os
import struct

from . import media as media_tools
from .model import LIKELY_WRONG, NOTE, PLEASE_CHECK, Finding, span, timestamp

ZERO_RUN = 16 * 1024
_PADDING_BOXES = {b"free", b"skip", b"wide"}
_MP4_FIRST_BOXES = {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip", b"pnot"}


def zero_runs(path: str, minimum: int = ZERO_RUN) -> list:
    """(start, end) byte ranges made of zeroes only, at least `minimum` long."""
    step = 4096
    runs = []
    start = None
    offset = 0
    blank = bytes(step)
    previous = b""
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1 << 20)
            if not chunk:
                break
            for i in range(0, len(chunk), step):
                piece = chunk[i:i + step]
                if piece == blank[: len(piece)]:
                    if start is None:
                        # count the zeroes at the tail of the block before
                        tail = len(previous) - len(previous.rstrip(b"\x00"))
                        start = offset - tail
                elif start is not None:
                    end = offset + len(piece) - len(piece.lstrip(b"\x00"))
                    if end - start >= minimum:
                        runs.append((start, end))
                    start = None
                previous = piece
                offset += len(piece)
    if start is not None and offset - start >= minimum:
        runs.append((start, offset))
    return runs


def mp4_boxes(path: str) -> tuple:
    """Top-level boxes as (type, start, declared end), or ([], False) if not MP4/MOV."""
    size = os.path.getsize(path)
    boxes = []
    with open(path, "rb") as handle:
        offset = 0
        while offset + 8 <= size:
            handle.seek(offset)
            header = handle.read(16)
            length, kind = struct.unpack(">I4s", header[:8])
            if not boxes and kind not in _MP4_FIRST_BOXES:
                return [], False
            if not all(32 <= c < 127 for c in kind):
                break
            if length == 1 and len(header) == 16:
                length = struct.unpack(">Q", header[8:16])[0]
            elif length == 0:
                length = size - offset
            if length < 8:
                break
            boxes.append((kind, offset, offset + length))
            offset += length
    return boxes, bool(boxes)


def _overlap(a: tuple, b: tuple) -> int:
    return max(0, min(a[1], b[1]) - max(a[0], b[0]))


def _uncompressed(codec: str) -> bool:
    return codec.startswith("pcm_") or codec in ("rawvideo", "v210", "r210")


def check_zeroes(path: str, info, decode_failed: bool) -> list:
    runs = zero_runs(path)
    if not runs:
        return []
    boxes, is_mp4 = mp4_boxes(path)
    if is_mp4:
        padding = [(s, e) for kind, s, e in boxes if kind in _PADDING_BOXES]
        runs = [r for r in runs if sum(_overlap(r, p) for p in padding) < 0.9 * (r[1] - r[0])]
    if not runs:
        return []

    codecs = {s.kind: s.codec for s in (info.video, info.audio) if s}
    listed = media_tools.packets(path)
    total = sum(e - s for s, e in runs)
    times = []
    hits_compressed = hits_uncompressed = False
    for kind, pts, pos, size in listed:
        if any(_overlap((pos, pos + size), r) > size // 2 for r in runs):
            if _uncompressed(codecs.get(kind, "")):
                hits_uncompressed = True
            else:
                hits_compressed = True
                if pts is not None:
                    times.append(pts)

    share = total / max(1, info.size)
    evidence = (
        f"{len(runs)} stretch(es) of zero bytes, {total:,} bytes "
        f"({share:.0%} of the file), first at byte {runs[0][0]:,}"
    )
    if hits_compressed or decode_failed:
        level = LIKELY_WRONG
    elif hits_uncompressed and not hits_compressed:
        level = NOTE  # digital silence or black in an uncompressed stream is all zeroes
    else:
        level = PLEASE_CHECK
    where = span(min(times), max(times)) if times else "whole file"
    return [Finding(
        id="file-blank-stretch",
        level=level,
        title="Part of the file is blank (zero bytes)",
        detail="A stretch of the file holds nothing but zeroes. Compressed picture and sound "
               "never look like that, so it was probably not written or copied properly.",
        where=where,
        evidence=evidence,
        howToFix="Export or copy the film again, then run this check on the new file.",
        start=min(times) if times else 0.0,
    )]


def check_truncated(path: str) -> list:
    boxes, is_mp4 = mp4_boxes(path)
    if not is_mp4:
        return []
    size = os.path.getsize(path)
    out = []
    for kind, start, end in boxes:
        if end > size:
            out.append(Finding(
                id="file-ends-early",
                level=LIKELY_WRONG,
                title="The file ends early",
                detail=f"The '{kind.decode('latin-1')}' part says it is longer than what is in the "
                       "file. A copy, upload or export was probably cut off.",
                evidence=f"{end - size:,} bytes are missing",
                howToFix="Export or copy the film again, then run this check on the new file.",
                start=0.0,
            ))
    return out


def check_file(path: str, info=None) -> tuple:
    """Return (findings, media info)."""
    info = info or media_tools.probe(path)
    findings: list = []
    if info.error:
        findings.append(Finding(
            id="file-unreadable",
            level=LIKELY_WRONG,
            title="The file cannot be read",
            detail="No player or checker can open it: it is damaged, unfinished, a playlist "
                   "or not a film.",
            evidence=info.error,
            howToFix="Export the film again and let the export finish.",
            start=0.0,
        ))
        findings.extend(check_truncated(path))
        return findings, info

    findings.extend(check_truncated(path))

    decoded = {}
    errors = []
    for stream, letter, name in ((info.video, "v", "picture"), (info.audio, "a", "sound")):
        if stream is None:
            continue
        result = media_tools.decode(path, letter)
        decoded[letter] = result
        if result.errors:
            errors.append((name, result.errors))
    for name, lines in errors:
        findings.append(Finding(
            id=f"{name}-decode-errors",
            level=LIKELY_WRONG,
            title=f"The {name} is damaged",
            detail=f"FFmpeg reported {len(lines)} error(s) while decoding the {name}. "
                   "Players may freeze, skip or show broken blocks.",
            evidence=" | ".join(lines[:3])[:400],
            howToFix="Export or copy the film again.",
            start=0.0,
        ))

    findings.extend(check_zeroes(path, info, bool(errors)))

    video = decoded.get("v")
    if video and info.video:
        declared = info.video.frames
        if declared and declared - video.frames > max(2, declared * 0.01):
            findings.append(Finding(
                id="frames-missing",
                level=LIKELY_WRONG,
                title="Picture frames are missing",
                detail="The file says it holds more frames than can be decoded.",
                evidence=f"{video.frames} of {declared} frames decoded",
                howToFix="Export or copy the film again.",
                start=video.seconds,
                where=timestamp(video.seconds),
            ))
        if video.frames == 0:
            findings.append(Finding(
                id="no-picture-decoded",
                level=LIKELY_WRONG,
                title="Not one picture frame could be decoded",
                detail="The film would play without a picture.",
                howToFix="Export the film again.",
                start=0.0,
            ))

    for letter, stream, name in (("v", info.video, "picture"), ("a", info.audio, "sound")):
        result = decoded.get(letter)
        if not result or not stream or not stream.duration or result.seconds <= 0:
            continue
        short = stream.duration - result.seconds
        # the decoded position may or may not include the stream's start offset
        if short - abs(stream.start) > max(0.5, stream.duration * 0.02):
            findings.append(Finding(
                id=f"{name}-ends-early",
                level=LIKELY_WRONG,
                title=f"The {name} ends before it should",
                detail=f"The file promises {stream.duration:.1f} s of {name} "
                       f"but only {result.seconds:.1f} s can be decoded.",
                where=timestamp(result.seconds),
                evidence=f"{short:.1f} s missing",
                howToFix="Export or copy the film again.",
                start=result.seconds,
            ))

    findings.extend(check_lengths(info, decoded))
    return findings, info


def check_lengths(info, decoded: dict) -> list:
    if not info.video or not info.audio:
        if info.video and not info.audio:
            return [Finding(
                id="no-sound-track",
                level=NOTE,
                title="The film has no sound track",
                detail="There is no sound stream in the file at all.",
                howToFix="If the film should have sound, export it again with sound.",
                start=0.0,
            )]
        return []
    video = info.video.duration or (decoded.get("v") and decoded["v"].seconds)
    audio = info.audio.duration or (decoded.get("a") and decoded["a"].seconds)
    if not video or not audio or (info.video.frames == 1):
        return []
    gap = abs(video - audio)
    if gap <= 0.5:
        return []
    longer, shorter = ("picture", "sound") if video > audio else ("sound", "picture")
    serious = gap > 3.0 and gap > 0.2 * max(video, audio)
    return [Finding(
        id="picture-sound-length",
        level=LIKELY_WRONG if serious else PLEASE_CHECK,
        title="Picture and sound are not the same length",
        detail=f"The {longer} runs {gap:.1f} s longer than the {shorter}.",
        where=span(min(video, audio), max(video, audio)),
        evidence=f"picture {video:.2f} s, sound {audio:.2f} s",
        howToFix=f"Trim the {longer} or extend the {shorter}, unless the difference is intended.",
        start=min(video, audio),
    )]
