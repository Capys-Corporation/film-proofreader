"""Build the planted-fault films, check each one and print what was found.

    python scripts/measure_accuracy.py out/flite            (all four stories)
    python scripts/measure_accuracy.py out/flite juice      (one story)
    python scripts/measure_accuracy.py out/flite --summary  (add the parts up)

--model NAME picks another speech model; --speech-only and --screen-only skip
the faults that the other half of the tool looks for.
    FILM_PROOFREADER_VOICE=piper:voice.onnx python scripts/measure_accuracy.py out/piper
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))

from scenarios import EXPECTED, cases, names_text, script_text, voice  # noqa: E402

from film_proofreader.runner import Options, check  # noqa: E402
from film_proofreader.models import default_model  # noqa: E402

SPOKEN = {"clean", "missing-sentence", "swapped-word", "wrong-name", "repeated-sentence",
          "added-sentence", "cut-off-ending", "zeroed-half"}
SEEN = {"clean", "misspelt-title", "misspelt-name", "wrong-price", "brief-text", "zeroed-half"}


def score(case, report) -> dict:
    expected = EXPECTED[case.fault]
    loud = [f for f in report.findings if f.level != "note"]
    hits = [f for f in report.findings if f.id in expected]
    # a zeroed or cut film brings other true findings with it
    also_true = {
        "zeroed-half": {"picture-decode-errors", "sound-decode-errors", "frames-missing", "words-missing",
                        "sound-ends-early", "picture-ends-early", "screen-text-missing", "ending-cut-off"},
        "cut-off-ending": {"ending-cut-off", "words-missing", "word-heard-differently"},
    }.get(case.fault, set())
    others = [f for f in loud if f.id not in expected | also_true]
    levels = {f.level for f in hits}
    found = "likely-wrong" if "likely-wrong" in levels else (
        "please-check" if "please-check" in levels else ("note" if levels else ""))
    return {
        "story": case.story.key, "fault": case.fault, "found": found,
        "others": [f"{f.level}:{f.id}:{f.evidence[:90]}" for f in others],
    }


def main(folder: str, only: list, options: Options) -> None:
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    faults = [f for f in EXPECTED
              if (options.screen or f in SPOKEN) and (options.speech or f in SEEN)]
    for case in cases(faults=faults):
        if only and case.story.key not in only:
            continue
        here = out / f"{case.story.key}-{case.fault}"
        film = case.build(here)
        started = time.time()
        report = check(str(film), script_text(case.story), names_text(case.story), options)
        row = score(case, report)
        row["seconds"] = round(time.time() - started, 1)
        row["incomplete"] = report.incomplete
        row["heard"] = " ".join(w.text for w in report.heard)
        row["screen"] = [t.text for t in report.screen_texts]
        rows.append(row)
        print(f"{row['story']:<6} {row['fault']:<18} {row['found'] or '-':<13} "
              f"{row['seconds']:>5}s  {'; '.join(row['others'])}", flush=True)
        name = "-".join(["results", *only]) + ".json"
        (out / name).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    summarise(rows)


def combine(folder: str) -> None:
    rows = []
    for part in sorted(Path(folder).glob("results*.json")):
        rows += json.loads(part.read_text("utf-8"))
    summarise(rows)


def summarise(rows: list) -> None:
    print(f"\nvoice: {voice()}")
    print("fault               films  likely-wrong  please-check  note  missed")
    for fault in EXPECTED:
        mine = [r for r in rows if r["fault"] == fault and fault != "clean"]
        if mine:
            count = lambda level: sum(r["found"] == level for r in mine)
            print(f"{fault:<19} {len(mine):>5} {count('likely-wrong'):>13} {count('please-check'):>13} "
                  f"{count('note'):>5} {count(''):>7}")
    planted = [r for r in rows if r["fault"] != "clean"]
    loud = [r for r in planted if r["found"] in ("likely-wrong", "please-check")]
    clean = [r for r in rows if r["fault"] == "clean"]
    alarms = [a for r in rows for a in r["others"]]
    print(f"found: {len(loud)} of {len(planted)}")
    print(f"clean films: {len(clean)}, with a likely-wrong: "
          f"{sum(any(a.startswith('likely') for a in r['others']) for r in clean)}, "
          f"with a please-check: {sum(any(a.startswith('please') for a in r['others']) for r in clean)}")
    print(f"false alarms on all films: {sum(a.startswith('likely') for a in alarms)} likely-wrong, "
          f"{sum(a.startswith('please') for a in alarms)} please-check")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", nargs="?", default="out/accuracy")
    parser.add_argument("stories", nargs="*")
    parser.add_argument("--summary", action="store_true")
    parser.add_argument("--model", default=default_model("en"))
    parser.add_argument("--speech-only", action="store_true")
    parser.add_argument("--screen-only", action="store_true")
    args = parser.parse_intermixed_args()
    if args.summary:
        combine(args.folder)
    else:
        main(args.folder, args.stories,
             Options(model=args.model, speech=not args.screen_only, screen=not args.speech_only))
