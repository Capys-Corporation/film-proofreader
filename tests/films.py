"""Make tiny films with ffmpeg for the tests."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
FONTS = [
    os.environ.get("FILM_PROOFREADER_FONT", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", *map(str, args)], check=True)


def plain_film(path: Path, seconds: float = 4, audio_seconds: float | None = None,
               extra: tuple = ()) -> Path:
    """A moving test picture with a tone."""
    audio_seconds = seconds if audio_seconds is None else audio_seconds
    ffmpeg(
        "-f", "lavfi", "-i", f"testsrc2=size=320x240:rate=25:duration={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={audio_seconds}",
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", *extra, path,
    )
    return path


def zero_second_half(source: Path, target: Path) -> Path:
    data = bytearray(source.read_bytes())
    start = len(data) // 2
    end = data.rfind(b"moov") - 4
    if end < start:
        end = len(data)
    data[start:end] = bytes(end - start)
    target.write_bytes(data)
    return target


def font() -> str:
    for candidate in FONTS:
        if candidate and os.path.isfile(candidate):
            return candidate
    return ""


def captioned_film(path: Path, captions: list, seconds: float, sound: Path | None = None,
                   size: tuple = (720, 1280)) -> Path:
    """Text on a soft moving background. captions: (text, start, end, y as a share)."""
    folder = path.parent
    filters = []
    for number, (text, start, end, y) in enumerate(captions):
        note = folder / f"{path.stem}-{number}.txt"
        note.write_text(text, encoding="utf-8")
        fontsize = min(56, int(size[0] * 1.55 / max(12, len(text))))
        filters.append(
            f"drawtext=fontfile='{_escape(font())}':textfile='{_escape(str(note))}':fontsize={fontsize}:"
            f"fontcolor=white:borderw=3:bordercolor=black:x=(w-text_w)/2:y=h*{y}:"
            f"enable='between(t,{start},{end})'"
        )
    background = f"gradients=size={size[0]}x{size[1]}:rate=25:speed=0.01:c0=0x1b3a4b:c1=0x6b4226:duration={seconds}"
    args = ["-f", "lavfi", "-i", background]
    if sound:
        args += ["-i", sound, "-af", "apad"]
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono"]
    args += ["-vf", ",".join(filters) or "null", "-t", f"{seconds}", "-c:v", "libx264",
             "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", path]
    ffmpeg(*args)
    return path


def _escape(value: str) -> str:
    return value.replace("\\", "/").replace(":", "\\:")


def page_film(path: Path, seconds: float = 5.0, title: str = "Fresh juice every morning") -> Path:
    """A shopping list full of slips, swaying through the picture under a still title."""
    folder = path.parent
    lines = [
        "Shopping for Satirday", "two loves of bred", "a bottel of mlik", "three ripe mangoe",
        "washing powdr", "candels for the cake", "ring the plumer", "collect the parsel",
    ]
    draw = []
    for number, line in enumerate(lines):
        note = folder / f"{path.stem}-page{number}.txt"
        note.write_text(line, encoding="utf-8")
        draw.append(
            f"drawtext=fontfile='{_escape(font())}':textfile='{_escape(str(note))}':"
            f"fontsize=34:fontcolor=black:x=30:y={40 + number * 62}"
        )
    heading = folder / f"{path.stem}-title.txt"
    heading.write_text(title, encoding="utf-8")
    graph = (
        f"color=white:size=480x560:rate=25:duration={seconds},{','.join(draw)},format=rgba,"
        "rotate=a='0.12+0.04*sin(2*t)':ow=620:oh=660:c=none[page];"
        f"gradients=size=720x1280:rate=25:speed=0.01:c0=0x1b3a4b:c1=0x6b4226:duration={seconds}[back];"
        "[back][page]overlay=x='20+24*t':y='380+18*t',"
        f"drawtext=fontfile='{_escape(font())}':textfile='{_escape(str(heading))}':fontsize=46:"
        "fontcolor=white:borderw=3:bordercolor=black:x=(w-text_w)/2:y=h*0.12"
    )
    ffmpeg("-filter_complex", graph, "-t", f"{seconds}", "-c:v", "libx264", "-preset", "veryfast",
           "-pix_fmt", "yuv420p", path)
    return path
