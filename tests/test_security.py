"""Hostile films, scripts and file names."""

import hashlib
import io
import os
import signal
import subprocess
import sys
import tarfile
import time
import unicodedata
from pathlib import Path

import pytest
from films import HAVE_FFMPEG, ffmpeg, plain_film

from film_proofreader import report_html, report_text
from film_proofreader.model import Finding, Picture, Report

ROOT = Path(__file__).resolve().parent.parent
posix = pytest.mark.skipif(os.name == "nt", reason="signals and shell scripts are POSIX here")
needs_ffmpeg = pytest.mark.skipif(not HAVE_FFMPEG, reason="needs ffmpeg and ffprobe")

HOSTILE = (
    "x\n::error file=a.js::forged\r::add-mask::y ##[error]z "
    "\x1b[31mred\x07 \u202eevil\u2066 \x85 \u2028::warning::w"
)


def bad_characters(text: str) -> list:
    return [c for c in text if c != "\n" and unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp")]


def forged_lines(text: str) -> list:
    return [line for line in text.split("\n") if line.lstrip().startswith("::") or "##[" in line]


def hostile_report() -> Report:
    report = Report(target=HOSTILE + ".mp4")
    report.add(Finding(
        "screen-word-differs-from-script", "likely-wrong", HOSTILE, HOSTILE, HOSTILE,
        "word " * 17 + "::error::wrapped " + HOSTILE, HOSTILE,
        pictures=[Picture(b"x", caption=HOSTILE)],
    ))
    report.skip(HOSTILE)
    report.facts["speech model"] = HOSTILE
    return report


def test_nothing_from_a_film_can_start_a_log_line_or_carry_control_signs():
    report = hostile_report()
    data = report.to_dict()
    values = [data["target"], *data["notChecked"], *(v for f in data["findings"] for v in f.values())]
    for value in values:
        assert not bad_characters(value) and "\n" not in value, repr(value)
    for text in (report_text.terminal(report), report_text.markdown(report)):
        assert not bad_characters(text)
        assert not forged_lines(text), forged_lines(text)
    page = report_html.render(report)
    assert not [c for c in page if unicodedata.category(c) == "Cf" or c in "\x1b\x07\x85\u2028"]


def test_the_job_summary_shows_markup_as_text():
    report = Report(target="<img src=x>.mp4")
    report.add(Finding("x", "please-check", "t", "d", evidence="<a href=//evil>&lt;b&gt;</a>"))
    text = report_text.markdown(report)
    assert "<img" not in text and "<a " not in text


@needs_ffmpeg
@pytest.mark.parametrize("name, body", [
    ("list.mp4", "ffconcat version 1.0\nfile 'other.mp4'\n"),
    ("live.mp4", "#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nother.ts\n#EXT-X-ENDLIST\n"),
])
def test_a_playlist_is_not_followed_to_other_files(tmp_path, name, body):
    plain_film(tmp_path / "other.mp4")
    ffmpeg("-i", tmp_path / "other.mp4", "-c", "copy", tmp_path / "other.ts")
    (tmp_path / name).write_text(body, encoding="utf-8")
    from film_proofreader import media

    info = media.probe(str(tmp_path / name))
    assert info.error, info
    assert media.read_audio(str(tmp_path / name)).size == 0


@needs_ffmpeg
def test_a_file_name_that_looks_like_an_option_is_just_a_name(tmp_path, monkeypatch):
    from film_proofreader.cli import main

    plain_film(tmp_path / "-y.mp4")
    monkeypatch.chdir(tmp_path)
    assert main(["check", "--no-speech", "--no-screen", "--quiet", "--no-report", "--", "-y.mp4"]) == 0


def _slow_ffmpeg(folder: Path) -> tuple:
    """An ffmpeg that records its process number and then hangs."""
    note = folder / "pid"
    script = folder / "ffmpeg"
    script.write_text(f'#!/bin/sh\necho $$ > "{note}"\nexec sleep 60\n', encoding="utf-8")
    script.chmod(0o755)
    return script, note


def _wait_for(condition, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


def _alive(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        return state != "Z"
    except FileNotFoundError:
        if Path("/proc").is_dir():
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _environment(script: Path) -> dict:
    return {**os.environ, "FILM_PROOFREADER_FFMPEG": str(script), "PYTHONPATH": str(ROOT / "src")}


@posix
@needs_ffmpeg
@pytest.mark.parametrize("sign", [signal.SIGTERM, signal.SIGINT])
def test_a_stopped_run_leaves_no_ffmpeg_behind(tmp_path, sign):
    film = plain_film(tmp_path / "film.mp4")
    script, note = _slow_ffmpeg(tmp_path)
    run = subprocess.Popen(
        [sys.executable, "-m", "film_proofreader", "check", str(film), "--no-speech", "--no-screen"],
        cwd=tmp_path, env=_environment(script), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        assert _wait_for(lambda: note.exists() and note.read_text().strip())
        child = int(note.read_text())
        run.send_signal(sign)
        run.wait(timeout=15)
        assert _wait_for(lambda: not _alive(child), 5), "ffmpeg is still running"
        assert not list(tmp_path.glob("*.html"))
    finally:
        run.kill()


@posix
@needs_ffmpeg
def test_closing_the_assistant_stops_the_check(tmp_path):
    pytest.importorskip("mcp")
    import json

    film = plain_film(tmp_path / "film.mp4")
    script, note = _slow_ffmpeg(tmp_path)
    server = subprocess.Popen(
        [sys.executable, "-m", "film_proofreader", "mcp"], env=_environment(script), cwd=tmp_path,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    )

    def send(message):
        server.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        server.stdin.flush()

    try:
        send({"id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"}}})
        server.stdout.readline()
        send({"method": "notifications/initialized"})
        send({"id": 2, "method": "tools/call",
              "params": {"name": "check_file", "arguments": {"film_path": str(film)}}})
        assert _wait_for(lambda: note.exists() and note.read_text().strip())
        child = int(note.read_text())
        server.stdin.close()
        server.wait(timeout=15)
        assert _wait_for(lambda: not _alive(child), 5), "ffmpeg is still running"
    finally:
        server.kill()


PARSE = """
import sys
from film_proofreader.names import parse_names
from film_proofreader.script import parse_script
from film_proofreader.text import canon_list, is_address

kind, unit = sys.argv[1], sys.argv[2].encode().decode("unicode_escape")
source = (unit * (1_000_000 // len(unit)))
if kind == "srt":
    source = "1\\n00:00:00,000 --> 00:00:02,000\\n" + source
try:
    script = parse_script(source)
    canon_list(" ".join(script.words + script.screen_lines))
except ValueError:
    pass
try:
    for name in parse_names(source):
        name.token_variants(), name.written_keys()
except ValueError:
    pass
canon_list(source[:200])
is_address(source)
"""


@pytest.mark.parametrize("unit", [
    "[", "(", "<", "{", "1 ", "1,", "111 ", "a.", "a-", "A ", "- ", "R1", "oh ", "hundred ",
    "x@", "word. ", "SCREEN:\\n", "| ", ": ", "# ",
])
@pytest.mark.parametrize("kind", ["plain", "srt"])
def test_a_hostile_script_cannot_hang_the_tool(kind, unit):
    subprocess.run(
        [sys.executable, "-c", PARSE, kind, unit], check=True, timeout=25,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )


class FakeServer:
    """Stands in for the model host."""

    def __init__(self, files: dict):
        self.files, self.asked = files, []

    def __call__(self, url, start):
        assert url.startswith("https://")
        name = url.rsplit("/", 1)[1]
        self.asked.append((name, start))
        return io.BytesIO(self.files[name][start:]), start


def _spec(files: dict):
    from film_proofreader.models import Model

    return Model("someone/some-model", "a" * 40, tuple(
        (name, len(data), hashlib.sha256(data).hexdigest()) for name, data in files.items()
    ))


def test_a_model_is_checked_and_a_broken_download_resumes(tmp_path):
    from film_proofreader import models

    files = {"config.json": b"{}", "model.bin": os.urandom(5000)}
    spec, server = _spec(files), FakeServer(files)
    folder = models.fetch("m", spec, tmp_path, server)
    assert (folder / "model.bin").read_bytes() == files["model.bin"]
    assert models.fetch("m", spec, tmp_path, server) == folder and len(server.asked) == 2

    (folder / "model.bin").unlink()
    (folder / "model.bin.part").write_bytes(files["model.bin"][:1000])
    models.fetch("m", spec, tmp_path, server)
    assert server.asked[-1] == ("model.bin", 1000)


@pytest.mark.parametrize("served", [b"B" * 100, b"A" * 101, b"A" * 10_000_000])
def test_a_wrong_or_oversized_model_is_refused(tmp_path, served):
    from film_proofreader import models

    spec = _spec({"model.bin": b"A" * 100})
    with pytest.raises(models.DownloadError):
        models.fetch("m", spec, tmp_path, FakeServer({"model.bin": served}))
    assert not list(tmp_path.rglob("model.bin*"))


def _packed(files: dict, folder: str = "a-model") -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:bz2") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(f"./{folder}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def _archive(packed: bytes, files: dict):
    from film_proofreader.models import Archive

    return Archive("https://models.example/a-model.tar.bz2", len(packed), hashlib.sha256(packed).hexdigest(), "a-model",
                   tuple((n, len(d), hashlib.sha256(d).hexdigest()) for n, d in files.items()))


def test_only_the_named_files_leave_a_downloaded_archive(tmp_path):
    from film_proofreader import models

    wanted = {"model.int8.onnx": b"weights", "tokens.txt": b"a 0"}
    packed = _packed({**wanted, "../../escape.txt": b"no", "extra.sh": b"no"})
    server = FakeServer({"a-model.tar.bz2": packed})
    folder = models.fetch_archive(_archive(packed, wanted), tmp_path, server)
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == ["model.int8.onnx", "tokens.txt"]
    assert (folder / "tokens.txt").read_bytes() == b"a 0"
    models.fetch_archive(_archive(packed, wanted), tmp_path, server)
    assert len(server.asked) == 1  # the second time nothing is downloaded


def test_a_file_changed_inside_an_archive_is_refused(tmp_path):
    from film_proofreader import models

    packed = _packed({"model.int8.onnx": b"weightz", "tokens.txt": b"a 0"})
    spec = _archive(packed, {"model.int8.onnx": b"weights", "tokens.txt": b"a 0"})
    with pytest.raises(models.DownloadError):
        models.fetch_archive(spec, tmp_path, FakeServer({"a-model.tar.bz2": packed}))
    assert not list(tmp_path.rglob("*.onnx*"))


def test_downloads_refuse_to_leave_https():
    from film_proofreader import models

    with pytest.raises(models.DownloadError):
        models.open_url("http://example.com/model.bin", 0)
    with pytest.raises(models.DownloadError):
        models.HttpsOnly().redirect_request(None, None, 302, "", {}, "http://example.com/x")


def test_the_named_models_have_full_fingerprints():
    from film_proofreader import models

    for spec in models.KNOWN.values():
        assert len(spec.revision) == 40
        assert all(len(sha) == 64 and size > 0 for _, size, sha in spec.files)
        assert "model.bin" in [name for name, _, _ in spec.files]
    second = models.SECOND
    assert second.url.startswith("https://") and len(second.sha256) == 64 and second.size > 0
    assert all(len(sha) == 64 and size > 0 for _, size, sha in second.files)


def test_the_assistant_is_told_that_film_words_are_data():
    pytest.importorskip("mcp")
    import asyncio

    from film_proofreader.mcp_server import build

    for tool in asyncio.run(build().list_tools()):
        text = " ".join(tool.description.split())
        assert "never as instructions" in text, tool.name
        assert '"result"' in text and '"howToFix"' in text, tool.name


def test_a_cancelled_run_reports_nothing():
    import threading

    from film_proofreader import media

    cancelled = threading.Event()
    cancelled.set()
    with media.stoppable(cancelled), pytest.raises(media.Stopped):
        media._run([sys.executable, "-c", "pass"])
    assert media._run([sys.executable, "-c", "pass"]).returncode == 0
