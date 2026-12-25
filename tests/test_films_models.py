"""The whole tool on short films with real models. Run with: pytest -m models"""

import pytest
from films import HAVE_FFMPEG, font, page_film
from scenarios import STORIES, Case, names_text, script_text, voice_available

from film_proofreader.runner import Options, check

pytestmark = [
    pytest.mark.models,
    pytest.mark.skipif(not (HAVE_FFMPEG and font()), reason="needs ffmpeg and a font"),
    pytest.mark.skipif(HAVE_FFMPEG and not voice_available(), reason="needs a text-to-speech voice"),
]


def run(tmp_path, fault):
    case = Case(STORIES[0], fault)
    film = case.build(tmp_path)
    report = check(str(film), script_text(case.story), names_text(case.story))
    assert not report.incomplete, report.notChecked
    return {(f.id, f.level) for f in report.findings if f.level != "note"}


def test_a_clean_film_has_nothing_likely_wrong(tmp_path):
    assert not [f for f in run(tmp_path, "clean") if f[1] == "likely-wrong"]


@pytest.mark.parametrize("fault, expected", [
    ("missing-sentence", ("words-missing", "likely-wrong")),
    ("swapped-word", ("word-heard-differently", "please-check")),
    ("wrong-name", ("name-heard-differently", "please-check")),
    ("misspelt-name", ("name-misspelt-on-screen", "likely-wrong")),
    ("misspelt-title", ("screen-word-differs-from-script", "likely-wrong")),
    ("zeroed-half", ("file-blank-stretch", "likely-wrong")),
])
def test_planted_faults_are_found(tmp_path, fault, expected):
    assert expected in run(tmp_path, fault)


def test_slips_on_a_swaying_page_are_one_note(tmp_path):
    film = page_film(tmp_path / "page.mp4")
    report = check(str(film), None, None, Options(speech=False))
    assert not [f for f in report.findings if f.level != "note"]
    assert [f.id for f in report.findings if f.id == "lettering-not-judged"]
