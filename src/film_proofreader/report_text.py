"""The readable summary, for the terminal and for a CI job summary."""

from __future__ import annotations

import html
import textwrap

from .model import LIKELY_WRONG, NOTE, PLEASE_CHECK, Report

LABELS = {LIKELY_WRONG: "LIKELY WRONG", PLEASE_CHECK: "PLEASE CHECK", NOTE: "NOTE"}
FOOTER = (
    "Automatic checks miss things. \"No difference found\" does not mean a film is correct "
    "or pronounced correctly: watch it before you publish it."
)


def headline(report: Report) -> str:
    wrong, check = report.count(LIKELY_WRONG), report.count(PLEASE_CHECK)
    if wrong:
        text = f"{wrong} likely wrong"
        if check:
            text += f", {check} to check"
    elif check:
        text = f"{check} to check"
    else:
        text = "No differences found"
    if report.incomplete:
        text += " (not everything could be checked)"
    return text


def terminal(report: Report) -> str:
    lines = [f"film-proofreader: {report.target}", headline(report), ""]
    for finding in report.sorted_findings():
        lines.append(f"{LABELS[finding.level]:<13} {finding.where:<18} {finding.title}")
        if finding.evidence:
            lines.extend(textwrap.wrap(finding.evidence, 88, initial_indent=" " * 14,
                                       subsequent_indent=" " * 14))
    if report.findings:
        lines.append("")
    if report.notChecked:
        lines.append("Not checked:")
        for item in report.notChecked:
            lines.extend(textwrap.wrap(item, 90, initial_indent="  - ", subsequent_indent="    "))
        lines.append("")
    lines.extend(textwrap.wrap(FOOTER, 92))
    return "\n".join(lines)


def _cell(text: str) -> str:
    """Text from a film or a script, made safe for a Markdown table cell."""
    text = html.escape(text, quote=False)
    for char in "\\`*_[]|#!~":
        text = text.replace(char, "\\" + char)
    return " ".join(text.split())


def markdown(report: Report) -> str:
    lines = [f"## film-proofreader: {_cell(report.target)}", "", f"**{headline(report)}**", ""]
    if report.findings:
        lines += ["| Level | When | What | Seen or heard |", "|---|---|---|---|"]
        for f in report.sorted_findings()[:50]:
            lines.append(f"| {LABELS[f.level].lower()} | {f.where} | {_cell(f.title)} | {_cell(f.evidence)} |")
        lines.append("")
    if report.notChecked:
        lines.append("Not checked: " + "; ".join(_cell(n) for n in report.notChecked))
        lines.append("")
    lines.append(FOOTER)
    return "\n".join(lines) + "\n"
