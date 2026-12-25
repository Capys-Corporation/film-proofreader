import json

import pytest
from films import HAVE_FFMPEG, ffmpeg, plain_film, zero_second_half

from film_proofreader import damage
from film_proofreader.cli import main

pytestmark = pytest.mark.skipif(not HAVE_FFMPEG, reason="needs ffmpeg and ffprobe")


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    return plain_film(tmp_path_factory.mktemp("films") / "clean.mp4")


def found(path):
    findings, _ = damage.check_file(str(path))
    return {f.id: f.level for f in findings}


def test_a_whole_film_has_no_findings(clean):
    assert found(clean) == {}


@pytest.mark.parametrize("container, codecs", [
    ("webm", ("-c:v", "libvpx", "-c:a", "libopus")),
    ("mkv", ()),
    ("mov", ()),
])
def test_other_containers_are_clean_too(tmp_path, container, codecs):
    path = plain_film(tmp_path / f"clean.{container}", extra=codecs)
    assert found(path) == {}


def test_a_zeroed_second_half_is_noticed(clean, tmp_path):
    result = found(zero_second_half(clean, tmp_path / "zeroed.mp4"))
    assert result["file-blank-stretch"] == "likely-wrong"


def test_zeroes_are_noticed_when_the_index_is_at_the_front(tmp_path):
    front = plain_film(tmp_path / "front.mp4", extra=("-movflags", "+faststart"))
    result = found(zero_second_half(front, tmp_path / "zeroed.mp4"))
    assert result["file-blank-stretch"] == "likely-wrong"


def test_a_copy_that_stopped_early_is_noticed(tmp_path):
    front = plain_film(tmp_path / "front.mp4", extra=("-movflags", "+faststart"))
    short = tmp_path / "short.mp4"
    short.write_bytes(front.read_bytes()[: front.stat().st_size * 2 // 3])
    result = found(short)
    assert result["file-ends-early"] == "likely-wrong"


def test_a_file_with_no_index_cannot_be_read(clean, tmp_path):
    short = tmp_path / "short.mp4"
    short.write_bytes(clean.read_bytes()[: clean.stat().st_size // 2])
    result = found(short)
    assert result["file-unreadable"] == "likely-wrong"


def test_sound_much_shorter_than_picture(tmp_path):
    path = plain_film(tmp_path / "short-sound.mp4", seconds=8, audio_seconds=3)
    assert found(path)["picture-sound-length"] == "likely-wrong"


def test_sound_a_little_longer_than_picture(tmp_path):
    path = plain_film(tmp_path / "long-sound.mp4", seconds=8, audio_seconds=9.2)
    assert found(path)["picture-sound-length"] == "please-check"


def test_uncompressed_silence_is_not_called_damage(tmp_path):
    path = tmp_path / "silent.mov"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=25:duration=3",
           "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "3",
           "-c:v", "libx264", "-c:a", "pcm_s16le", path)
    assert found(path).get("file-blank-stretch") in (None, "note")


def test_command_line_exit_codes_and_outputs(clean, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    quick = ["--no-speech", "--no-screen", "--quiet"]
    assert main(["check", str(clean), "--json", "out.json", *quick]) == 0
    assert (tmp_path / "clean-proof.html").exists()
    data = json.loads((tmp_path / "out.json").read_text("utf-8"))
    assert data["summary"]["likelyWrong"] == 0
    assert any("Spoken words" in item for item in data["notChecked"])

    zeroed = zero_second_half(clean, tmp_path / "zeroed.mp4")
    assert main(["check", str(zeroed), "--json", "-", "--no-report", *quick]) == 1
    assert json.loads(capsys.readouterr().out.split("\n", 0)[0] or "{}")["summary"]["likelyWrong"] >= 1


def test_could_not_check_is_exit_code_2(tmp_path, capsys):
    assert main(["check", str(tmp_path / "nothing.mp4")]) == 2
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    assert main(["check", str(empty)]) == 2
    assert "could not check" in capsys.readouterr().err


def test_the_report_never_overwrites_an_input(clean, tmp_path):
    before = clean.read_bytes()
    code = main(["check", str(clean), "--report", str(clean), "--no-speech", "--no-screen", "--quiet"])
    assert code == 2
    assert clean.read_bytes() == before
