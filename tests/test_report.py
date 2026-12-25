import json
import re

from film_proofreader import report_html, report_text
from film_proofreader.model import Clip, Finding, Picture, Report, timestamp


def report(**kwargs):
    r = Report(target="film.mp4", **kwargs)
    r.add(
        Finding("b-note", "note", "A note", "detail", start=1.0),
        Finding("a-wrong", "likely-wrong", "<script>alert(1)</script>", "d", "0:02.0", "a | b", "fix",
                start=2.0, pictures=[Picture(b"xx")], clips=[Clip(b"yy")]),
    )
    r.notChecked.append("Something.")
    return r


def test_json_has_exactly_the_agreed_shape():
    data = json.loads(json.dumps(report().to_dict()))
    assert list(data) == ["tool", "version", "target", "checkedAt", "summary", "findings", "notChecked"]
    assert data["tool"] == "film-proofreader"
    assert data["summary"] == {"likelyWrong": 1, "pleaseCheck": 0, "notes": 1}
    assert [f["id"] for f in data["findings"]] == ["a-wrong", "b-note"]
    for finding in data["findings"]:
        assert list(finding) == ["id", "level", "title", "detail", "where", "evidence", "howToFix"]


def test_exit_codes():
    clean = Report(target="x")
    assert clean.exit_code() == 0
    clean.add(Finding("x", "please-check", "t", "d"))
    assert clean.exit_code() == 0
    assert clean.exit_code("please-check") == 1
    clean.incomplete = True
    assert clean.exit_code() == 2
    clean.add(Finding("y", "likely-wrong", "t", "d"))
    assert clean.exit_code() == 1


def test_times():
    assert timestamp(0) == "0:00.0"
    assert timestamp(75.25) == "1:15.2"
    assert timestamp(59.99) == "1:00.0"


def test_html_is_self_contained_and_escaped():
    page = report_html.render(report())
    assert "<script" not in page
    assert "&lt;script&gt;" in page
    assert "data:image/jpeg;base64," in page and "data:audio/wav;base64," in page
    assert not re.search(r'(?:src|href)="(?!data:)', page)
    assert "default-src 'none'" in page


def test_markdown_does_not_let_text_break_the_table():
    text = report_text.markdown(report())
    assert "a \\| b" in text
    assert "<script>" not in text
