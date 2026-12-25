"""MCP server over stdio, for AI assistants.

Answers are kept short: the worst findings first, with the full report written
to a file that can be opened by a person.
"""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
from pathlib import Path

from . import report_html
from .model import LEVELS, Report
from .report_text import headline
from .runner import CannotCheck, Options, check, read_text
from .speech import DEFAULT_MODEL

MAX_FINDINGS = 15


def _short(text: str, limit: int = 220) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."


def brief(report: Report, report_path: str = "", level: str = "please-check") -> dict:
    """A report cut down to what an assistant can act on."""
    wanted = LEVELS[: LEVELS.index(level) + 1]
    matching = [f for f in report.sorted_findings() if f.level in wanted]
    data = report.to_dict()
    out = {
        "result": headline(report),
        "summary": data["summary"],
        "findings": [
            {"id": f.id, "level": f.level, "where": f.where, "title": f.title,
             "evidence": _short(f.evidence), "howToFix": _short(f.howToFix, 160)}
            for f in matching[:MAX_FINDINGS]
        ],
        "notChecked": [_short(n, 120) for n in report.notChecked],
    }
    if len(matching) > MAX_FINDINGS:
        out["moreFindings"] = len(matching) - MAX_FINDINGS
    if report_path:
        out["htmlReport"] = report_path
    return out


def run(film_path: str, script_path: str = "", script_text: str = "", names_path: str = "",
        names_text: str = "", report_path: str = "", model: str = DEFAULT_MODEL,
        language: str = "en", options: Options | None = None) -> dict:
    try:
        script = read_text(script_path) if script_path else (script_text or None)
        names = read_text(names_path) if names_path else (names_text or None)
        # nothing but the protocol may be written to standard output
        with contextlib.redirect_stdout(sys.stderr):
            report = check(film_path, script, names, options or Options(model, language))
    except (CannotCheck, OSError) as error:
        return {"error": f"could not check: {error}"}

    if not report_path:
        folder = tempfile.mkdtemp(prefix="film-proofreader-")
        report_path = os.path.join(folder, f"{Path(film_path).stem}-proof.html")
    elif not report_path.lower().endswith((".html", ".htm")):
        return {"error": "report_path must end in .html"}
    try:
        Path(report_path).write_text(report_html.render(report), encoding="utf-8")
    except OSError:
        report_path = ""
    return brief(report, report_path)


def build():
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as error:  # pragma: no cover - depends on the install
        raise SystemExit(
            'The MCP server needs one more package: pip install "film-proofreader[mcp]"'
        ) from error

    server = FastMCP("film-proofreader", log_level="ERROR")

    @server.tool()
    def check_film(film_path: str, script_path: str = "", script_text: str = "",
                   names_path: str = "", names_text: str = "", report_path: str = "") -> dict:
        """Proofread a finished short film on this computer: is the file damaged, are the
        spoken words those of the script, are names and on-screen words right?

        Give the script as a file path or as text. A names file lists brands and web
        addresses, one per line. Takes a few minutes for a one-minute film.
        "likely-wrong" means fix it; "please-check" means a person should look or listen.
        No finding never proves that a film is correct or pronounced correctly.
        """
        return run(film_path, script_path, script_text, names_path, names_text, report_path)

    @server.tool()
    def check_file(film_path: str) -> dict:
        """Quick check that a video file is whole: decodes every frame and all sound,
        looks for blank stretches, a file that ends early and picture and sound of
        different length. Does not listen to or read the film."""
        return run(film_path, options=Options(speech=False, screen=False))

    return server


def serve() -> int:
    build().run()
    return 0
