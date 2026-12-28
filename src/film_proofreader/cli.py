"""The command line."""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
from pathlib import Path

from . import __version__, media, models
from .model import EXIT_COULD_NOT_CHECK, LIKELY_WRONG, PLEASE_CHECK, clean


class Parser(argparse.ArgumentParser):
    def error(self, message):
        super().error(clean(message))  # it can quote a file name


def parser() -> argparse.ArgumentParser:
    top = Parser(
        prog="film-proofreader",
        description="Check a finished short film against its script, on your own computer.",
    )
    top.add_argument("--version", action="version", version=f"film-proofreader {__version__}")
    commands = top.add_subparsers(dest="command", required=True)

    check = commands.add_parser(
        "check", help="check a film",
        epilog="Exit code: 0 nothing likely wrong, 1 something likely wrong, 2 could not check.",
    )
    check.add_argument("film", help="the video file")
    check.add_argument("--script", help="plain-text script of what should be said and shown")
    check.add_argument("--names", help="names file: brands, people, web addresses")
    check.add_argument("--report", help="HTML report to write (default: <film>-proof.html here)")
    check.add_argument("--no-report", action="store_true", help="do not write an HTML report")
    check.add_argument("--json", dest="json_path", metavar="PATH", help="write JSON here; - for the screen")
    check.add_argument("--summary-markdown", metavar="PATH", help="add a Markdown summary to this file")
    check.add_argument("--fail-on", choices=[LIKELY_WRONG, PLEASE_CHECK], default=LIKELY_WRONG,
                       help="what makes the exit code 1 (default: %(default)s)")
    check.add_argument("--model", default="",
                       help="Whisper model name or folder (default: small.en for English, else small)")
    check.add_argument("--language", default="en", help="spoken language, or auto (default: %(default)s)")
    check.add_argument("--threads", type=int, default=0, help="CPU threads (default: all)")
    check.add_argument("--no-speech", action="store_true", help="skip the spoken words")
    check.add_argument("--one-listener", action="store_true",
                       help="do not check doubts with the second speech model (more false alarms)")
    check.add_argument("--no-screen", action="store_true", help="skip the on-screen words")
    check.add_argument("--quiet", action="store_true", help="no progress messages")

    fetch = commands.add_parser("models", help="download the speech models now, for offline use")
    fetch.add_argument("--model", default="")
    fetch.add_argument("--language", default="en")

    commands.add_parser("mcp", help="run as an MCP server over stdio")
    return top


def _same_file(a: str, b: str) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _stop_cleanly(number, _frame):
    media.stop()
    raise SystemExit(128 + number)


def run_check(args) -> int:
    signals = [getattr(signal, n) for n in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, n)]
    before = {}
    for number in signals:
        try:
            before[number] = signal.signal(number, _stop_cleanly)
        except ValueError:  # not the main thread
            break
    try:
        return _check(args)
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)


def _check(args) -> int:
    from . import report_html, report_text
    from .runner import CannotCheck, Options, check, read_text

    def progress(message, _seen=[""]):
        stage = message.split(",")[0]
        if not args.quiet and stage != _seen[0]:
            _seen[0] = stage
            print(f"... {clean(stage)}", file=sys.stderr, flush=True)

    try:
        script = read_text(args.script) if args.script else None
        names = read_text(args.names) if args.names else None
        report = check(
            args.film, script, names,
            Options(args.model, args.language, not args.no_speech, not args.no_screen, args.threads,
                    not args.one_listener),
            progress,
        )
    except (CannotCheck, OSError) as error:
        print(f"film-proofreader: could not check: {clean(error)}", file=sys.stderr)
        return EXIT_COULD_NOT_CHECK

    target = None
    if not args.no_report:
        target = args.report or f"{Path(args.film).stem}-proof.html"
    outputs = [p for p in (target, args.json_path, args.summary_markdown) if p and p != "-"]
    if any(_same_file(p, i) for p in outputs for i in (args.film, args.script, args.names) if i):
        print("film-proofreader: an output path is one of the input files", file=sys.stderr)
        return EXIT_COULD_NOT_CHECK

    as_json = json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
    try:
        if target:
            Path(target).write_text(report_html.render(report), encoding="utf-8")
        if args.json_path and args.json_path != "-":
            Path(args.json_path).write_text(as_json + "\n", encoding="utf-8")
        if args.summary_markdown:
            with open(args.summary_markdown, "a", encoding="utf-8") as handle:
                handle.write(report_text.markdown(report))
    except OSError as error:
        print(f"film-proofreader: could not write the report: {clean(error)}", file=sys.stderr)
        return EXIT_COULD_NOT_CHECK

    if args.json_path == "-":
        print(as_json)
    else:
        print(report_text.terminal(report))
        if target:
            print(f"\nReport: {clean(target)}")
    return report.exit_code(args.fail_on)


def main(argv: list | None = None) -> int:
    # file names and heard words can hold characters an old console cannot show
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parser().parse_args(argv)
    if args.command == "check":
        return run_check(args)
    if args.command == "models":
        from .speech import Recogniser

        try:
            name = Recogniser(args.model, args.language).name
            if args.language == "en":
                from .fit import SecondListener

                SecondListener()
                name += " and the second listener"
        except Exception as error:
            print(f"film-proofreader: could not get the model: {clean(error)}", file=sys.stderr)
            return EXIT_COULD_NOT_CHECK
        print(f"Model ready: {clean(name)}")
        return 0
    from .mcp_server import serve

    return serve()
