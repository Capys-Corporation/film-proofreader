"""Everything that talks to ffmpeg and ffprobe.

They are separate programs that the user installs. Nothing here links to them.
"""

from __future__ import annotations

import atexit
import contextlib
import json
import os
import shutil
import subprocess
import threading
from dataclasses import dataclass, field

import numpy as np

SAMPLE_RATE = 16_000


class ToolMissing(RuntimeError):
    pass


def tool(name: str) -> str:
    override = os.environ.get(f"FILM_PROOFREADER_{name.upper()}")
    found = override or shutil.which(name)
    if not found:
        raise ToolMissing(
            f"{name} was not found. Install FFmpeg (it includes ffmpeg and ffprobe) "
            "and make sure it is on your PATH."
        )
    return found


# Real film and sound containers. Playlists and manifests, which point at other
# files or addresses, are deliberately not on the list.
FORMATS = "mov,matroska,webm,avi,mpegts,mpeg,flv,asf,ogg,gif,wav,mp3,flac,aac,mxf,h264,hevc,m4v"

_running: dict = {}  # process -> the cancel flag of the run that started it
_stopped = False
_local = threading.local()


class Stopped(RuntimeError):
    pass


@contextlib.contextmanager
def stoppable(cancelled: threading.Event):
    """Tie the processes started on this thread to one run that can be cancelled."""
    before = getattr(_local, "cancelled", None)
    _local.cancelled = cancelled
    try:
        yield
    finally:
        _local.cancelled = before


def _halted(cancelled) -> bool:
    return _stopped or (cancelled is not None and cancelled.is_set())


def _kill(process) -> None:
    if process.poll() is None:
        process.kill()


def stop(cancelled: threading.Event | None = None) -> None:
    """Kill the ffmpeg processes of one run, or of all of them, and start no more.

    This only kills, so it is safe inside a signal handler.
    """
    global _stopped
    if cancelled is None:
        _stopped = True
    else:
        cancelled.set()
    for process, owner in list(_running.items()):
        if cancelled is None or owner is cancelled:
            _kill(process)


def kill_running() -> None:
    for process in list(_running):
        _end(process)


def _start(args: list, **options) -> subprocess.Popen:
    cancelled = getattr(_local, "cancelled", None)
    if _halted(cancelled):
        raise Stopped("the run was stopped")
    process = subprocess.Popen(args, stdin=subprocess.DEVNULL, **options)
    _running[process] = cancelled
    if _halted(cancelled):  # stopped while it was starting
        _kill(process)
    return process


def _end(process: subprocess.Popen) -> None:
    _kill(process)
    process.wait()
    _running.pop(process, None)


def _check_not_stopped() -> None:
    # a killed ffmpeg gives part of a film, which must never be reported as the film
    if _halted(getattr(_local, "cancelled", None)):
        raise Stopped("the run was stopped")


atexit.register(kill_running)


def _run(args: list) -> subprocess.CompletedProcess:
    process = _start(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        out, err = process.communicate()
    finally:
        _end(process)
    _check_not_stopped()
    return subprocess.CompletedProcess(args, process.returncode, out, err)


def _input(path: str) -> list:
    """Options that open one local file and nothing else.

    "file:" keeps a name that starts with "-" or looks like an address a plain
    file name.
    """
    return ["-protocol_whitelist", "file,pipe", "-format_whitelist", FORMATS,
            "-i", "file:" + os.path.abspath(path)]


@dataclass
class Stream:
    kind: str
    codec: str
    duration: float | None = None
    start: float = 0.0
    width: int = 0
    height: int = 0
    frames: int | None = None  # as declared in the file
    fps: float = 0.0


@dataclass
class Media:
    path: str
    size: int
    container: str = ""
    duration: float | None = None
    video: Stream | None = None
    audio: Stream | None = None
    error: str = ""  # set when the file cannot be read at all


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _tag_duration(stream: dict):
    """Matroska and WebM keep each stream's length in a tag such as 00:01:02.5."""
    value = (stream.get("tags") or {}).get("DURATION")
    if not value:
        return None
    try:
        hours, minutes, seconds = value.split(":")
        return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    except ValueError:
        return None


def probe(path: str) -> Media:
    media = Media(path=path, size=os.path.getsize(path))
    result = _run(
        [tool("ffprobe"), "-v", "error", "-print_format", "json",
         "-show_format", "-show_streams", *_input(path)]
    )
    try:
        data = json.loads(result.stdout or b"{}")
    except ValueError:
        data = {}
    if result.returncode != 0 or not data.get("streams"):
        lines = result.stderr.decode("utf-8", "replace").strip().splitlines()
        media.error = lines[-1] if lines else "no picture or sound found"
        return media
    fmt = data.get("format", {})
    media.container = fmt.get("format_name", "")
    media.duration = _float(fmt.get("duration"))
    for raw in data["streams"]:
        kind = raw.get("codec_type")
        if kind not in ("video", "audio"):
            continue
        if (raw.get("disposition") or {}).get("attached_pic"):
            continue
        if getattr(media, kind) is not None:
            continue
        stream = Stream(
            kind=kind,
            codec=raw.get("codec_name", ""),
            duration=_float(raw.get("duration")) or _tag_duration(raw),
            start=_float(raw.get("start_time")) or 0.0,
        )
        if kind == "video":
            stream.width = int(raw.get("width") or 0)
            stream.height = int(raw.get("height") or 0)
            rotation = 0
            for side in raw.get("side_data_list") or []:
                if "rotation" in side:
                    rotation = int(float(side["rotation"]))
            if abs(rotation) % 180 == 90:
                stream.width, stream.height = stream.height, stream.width
            frames = raw.get("nb_frames")
            stream.frames = int(frames) if str(frames or "").isdigit() else None
            num, _, den = str(raw.get("avg_frame_rate") or "0/1").partition("/")
            stream.fps = (_float(num) or 0.0) / (_float(den) or 1.0)
        setattr(media, kind, stream)
    if media.video is None and media.audio is None:
        media.error = "no picture or sound found"
    return media


@dataclass
class Decode:
    frames: int = 0
    seconds: float = 0.0
    errors: list = field(default_factory=list)


# Messages ffmpeg prints at "error" level that do not mean the file is damaged.
HARMLESS = (
    "non monotonically increasing dts",
    "non-monotonous dts",
    "non monotonous dts",
    "application provided invalid",
    "could not find codec parameters",
    "estimating duration from bitrate",
    "timestamps are unset",
)


def decode(path: str, kind: str) -> Decode:
    """Decode every frame of the first video ('v') or sound ('a') stream."""
    args = [tool("ffmpeg"), "-v", "error", "-nostdin", "-progress", "pipe:1", "-nostats",
            *_input(path), "-map", f"0:{kind}:0"]
    if kind == "v":
        args += ["-fps_mode", "passthrough"]
    args += ["-f", "null", "-"]
    result = _run(args)
    out = Decode()
    for line in result.stdout.decode("utf-8", "replace").splitlines():
        key, _, value = line.partition("=")
        if key == "frame" and value.strip().isdigit():
            out.frames = int(value)
        elif key == "out_time_us" and value.strip().lstrip("-").isdigit():
            out.seconds = max(0.0, int(value) / 1_000_000)
    for line in result.stderr.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if line and not any(h in line.lower() for h in HARMLESS):
            out.errors.append(line)
    if result.returncode != 0 and not out.errors:
        out.errors.append(f"ffmpeg stopped with code {result.returncode}")
    return out


def packets(path: str) -> list:
    """(codec type, time, byte position, size) of every packet that can be found."""
    result = _run(
        [tool("ffprobe"), "-v", "quiet", "-show_entries",
         "packet=codec_type,pts_time,pos,size", "-of", "csv=p=0", *_input(path)]
    )
    found = []
    for line in result.stdout.decode("utf-8", "replace").splitlines():
        parts = line.strip().split(",")
        if len(parts) < 4:
            continue
        kind, pts, size, pos = parts[0], parts[1], parts[2], parts[3]
        if pos.isdigit() and size.isdigit():
            found.append((kind, _float(pts), int(pos), int(size)))
    return found


def read_audio(path: str) -> np.ndarray:
    """All the sound as 16 kHz mono, lined up with the picture."""
    result = _run(
        [tool("ffmpeg"), "-v", "quiet", "-nostdin", *_input(path), "-map", "0:a:0",
         "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", str(SAMPLE_RATE),
         "-f", "f32le", "pipe:1"]
    )
    data = result.stdout[: len(result.stdout) // 4 * 4]
    return np.frombuffer(data, dtype=np.float32).copy()


def frame_size(width: int, height: int, longest: int = 1280) -> tuple:
    scale = min(1.0, longest / max(width, height))
    return max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2)


def read_frames(path: str, width: int, height: int, fps: float):
    """Yield (time, picture) pairs, pictures as BGR arrays."""
    args = [tool("ffmpeg"), "-v", "quiet", "-nostdin", *_input(path), "-map", "0:v:0",
            "-vf", f"fps={fps},scale={width}:{height}",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    process = _start(args, stdout=subprocess.PIPE)
    size = width * height * 3
    index = 0
    try:
        while True:
            data = process.stdout.read(size)
            if len(data) < size:
                break
            yield index / fps, np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
            index += 1
    finally:
        process.stdout.close()
        _end(process)
    _check_not_stopped()
