"""One self-contained HTML page: no scripts and nothing fetched from anywhere."""

from __future__ import annotations

import base64
import html
import os

from . import __version__
from .model import LIKELY_WRONG, NOTE, PLEASE_CHECK, Report, span
from .report_text import FOOTER, headline

_CSS = """
:root{color-scheme:light dark;--bg:#f6f5f2;--card:#fff;--ink:#1d1c1a;--soft:#6a675f;--line:#e3e0d8;
--wrong:#b42318;--wrong-bg:#fdecea;--check:#8a5300;--check-bg:#fdf1d8;--note:#1f5a85;--note-bg:#e6f0f8;
--ok:#1c6b3a;--ok-bg:#e4f3e8}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--card:#1e1e1c;--ink:#ecebe6;--soft:#a5a299;
--line:#33322e;--wrong:#ff9b91;--wrong-bg:#3a1a17;--check:#f2c063;--check-bg:#362810;--note:#8fc4ee;
--note-bg:#13293a;--ok:#8ed3a4;--ok-bg:#14301f}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:46rem;margin:0 auto;padding:2rem 1.25rem 3rem}
h1{font-size:1.5rem;line-height:1.25;margin:.1rem 0 .25rem;overflow-wrap:anywhere}
h2{font-size:1.05rem;margin:2rem 0 .75rem}
.kicker,.meta{color:var(--soft);font-size:.875rem;margin:0}
.verdict{margin:1.25rem 0;padding:.9rem 1.1rem;border-radius:.75rem;font-weight:600;font-size:1.15rem}
.verdict.wrong{background:var(--wrong-bg);color:var(--wrong)}
.verdict.check{background:var(--check-bg);color:var(--check)}
.verdict.ok{background:var(--ok-bg);color:var(--ok)}
.card{background:var(--card);border:1px solid var(--line);border-radius:.75rem;padding:1rem 1.1rem;
margin:0 0 .75rem}
.top{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap;margin-bottom:.35rem}
.tag{font-size:.75rem;font-weight:700;padding:.15rem .5rem;border-radius:99px;white-space:nowrap}
.likely-wrong .tag{background:var(--wrong-bg);color:var(--wrong)}
.please-check .tag{background:var(--check-bg);color:var(--check)}
.note .tag{background:var(--note-bg);color:var(--note)}
.when{color:var(--soft);font-size:.875rem;font-variant-numeric:tabular-nums}
h3{font-size:1rem;margin:0 0 .3rem}
p{margin:.3rem 0}
.evidence{background:var(--bg);border-radius:.5rem;padding:.5rem .7rem;overflow-wrap:anywhere;
font-size:.95rem}
.fix{color:var(--soft);font-size:.9rem}
figure{margin:.6rem 0 0}
img{max-width:100%;height:auto;border-radius:.5rem;border:1px solid var(--line);display:block}
audio{width:100%;max-width:24rem;display:block;margin-top:.2rem;height:2.5rem}
figcaption{color:var(--soft);font-size:.8rem;margin-top:.2rem}
details{background:var(--card);border:1px solid var(--line);border-radius:.75rem;padding:.7rem 1.1rem;
margin:0 0 .75rem}
summary{cursor:pointer;font-weight:600}
table{width:100%;border-collapse:collapse;font-size:.9rem;margin-top:.5rem}
td{border-top:1px solid var(--line);padding:.3rem .5rem .3rem 0;vertical-align:top;overflow-wrap:anywhere}
td:first-child{color:var(--soft);white-space:nowrap;font-variant-numeric:tabular-nums}
ul{margin:.3rem 0;padding-left:1.2rem}
footer{color:var(--soft);font-size:.85rem;margin-top:2rem;border-top:1px solid var(--line);padding-top:1rem}
"""

_TAGS = {LIKELY_WRONG: "Likely wrong", PLEASE_CHECK: "Please check", NOTE: "Note"}


def _e(value) -> str:
    return html.escape(str(value), quote=True)


def _uri(mime: str, data: bytes) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def _card(finding) -> str:
    parts = [
        f'<article class="card {finding.level}"><div class="top"><span class="tag">{_TAGS[finding.level]}</span>'
        f'<span class="when">{_e(finding.where)}</span></div>',
        f"<h3>{_e(finding.title)}</h3><p>{_e(finding.detail)}</p>",
    ]
    if finding.evidence:
        parts.append(f'<p class="evidence">{_e(finding.evidence)}</p>')
    for picture in finding.pictures:
        parts.append(
            f'<figure><img src="{_uri(picture.mime, picture.data)}" alt="{_e(finding.evidence)}">'
            f"<figcaption>{_e(picture.caption)}</figcaption></figure>"
        )
    for clip in finding.clips:
        parts.append(
            f'<figure><audio controls preload="metadata" src="{_uri("audio/wav", clip.data)}"></audio>'
            f"<figcaption>{_e(clip.caption)}</figcaption></figure>"
        )
    if finding.howToFix:
        parts.append(f'<p class="fix">{_e(finding.howToFix)}</p>')
    parts.append("</article>")
    return "".join(parts)


def render(report: Report) -> str:
    name = os.path.basename(report.target)
    state = "wrong" if report.count(LIKELY_WRONG) else (
        "check" if report.count(PLEASE_CHECK) or report.incomplete else "ok")
    facts = " &middot; ".join(_e(f"{k}: {v}") for k, v in report.facts.items())
    out = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; '
        "media-src data:; style-src 'unsafe-inline'\">",
        f"<title>Proof report: {_e(name)}</title><style>{_CSS}</style></head><body><main>",
        f'<p class="kicker">Film proof report</p><h1>{_e(name)}</h1>',
        f'<p class="meta">Checked {_e(report.checkedAt)}{" &middot; " + facts if facts else ""}</p>',
        f'<p class="verdict {state}">{_e(headline(report))}</p>',
    ]
    findings = report.sorted_findings()
    out.extend(_card(f) for f in findings)
    if not findings:
        out.append('<p>Nothing to report from the checks that ran.</p>')
    if report.notChecked:
        out.append('<h2>Not checked</h2><div class="card"><ul>')
        out.extend(f"<li>{_e(item)}</li>" for item in report.notChecked)
        out.append("</ul></div>")
    if report.heard or report.screen_texts:
        out.append("<h2>What the checker made of the film</h2>")
    if report.heard:
        out.append(f"<details><summary>Words heard</summary><p>{_e(' '.join(w.text for w in report.heard))}</p></details>")
    if report.screen_texts:
        out.append("<details><summary>Words read on screen</summary><table>")
        for text in sorted(report.screen_texts, key=lambda t: t.start):
            out.append(f"<tr><td>{_e(span(text.start, text.end))}</td><td>{_e(text.text)}</td></tr>")
        out.append("</table></details>")
    out.append(
        f"<footer><p>{_e(FOOTER)}</p><p>Made with film-proofreader {__version__} on this computer. "
        "Nothing was uploaded.</p></footer></main></body></html>\n"
    )
    return "".join(out)
