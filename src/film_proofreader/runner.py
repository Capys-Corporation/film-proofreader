"""Run all the checks on one film."""

from __future__ import annotations

import os
from dataclasses import dataclass

from . import damage, onscreen
from . import media as media_tools
from .model import NOTE, Finding, Report
from .names import parse_names
from .script import Script, parse_script
from .models import default_model
from .speech import Recogniser, level_db
from .spoken import Comparison, cut_at_end, names_without_script, soften_by_captions


class CannotCheck(RuntimeError):
    """Nothing could be checked at all."""


@dataclass
class Options:
    model: str = ""  # empty: chosen from the language
    language: str = "en"
    speech: bool = True
    screen: bool = True
    threads: int = 0
    second: bool = True  # a second listener for whatever the first one heard differently


def read_text(path: str) -> str:
    """A small text file in UTF-8, or in the encoding old Windows editors used."""
    with open(path, "rb") as handle:
        data = handle.read(2_000_001)
    if len(data) > 2_000_000:
        raise CannotCheck(f"{path} is too large to be a script or names file")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def check(film: str, script_text: str | None = None, names_text: str | None = None,
          options: Options | None = None, progress=None) -> Report:
    options = options or Options()
    say = progress or (lambda message: None)
    if not os.path.isfile(film):
        raise CannotCheck(f"no such file: {film}")
    if os.path.getsize(film) == 0:
        raise CannotCheck(f"the file is empty: {film}")

    try:
        script: Script | None = parse_script(script_text) if script_text is not None else None
        names = parse_names(names_text) if names_text else []
    except ValueError as error:
        raise CannotCheck(str(error)) from error
    if script is not None and not script.words and not script.screen_lines:
        raise CannotCheck("the script has no words in it")
    report = Report(target=film)

    say("checking the file")
    try:
        findings, info = damage.check_file(film)
    except media_tools.ToolMissing as error:
        raise CannotCheck(str(error)) from error
    report.add(*findings)
    if info.error:
        report.incomplete = True
        report.skip("Speech and on-screen words: the file could not be opened.")
        return report

    if info.duration:
        report.facts["length"] = f"{info.duration:.1f} s"
    if info.video:
        report.facts["picture"] = f"{info.video.width} x {info.video.height}"

    _check_speech(report, info, script, names, options, say)
    _check_screen(report, info, script, names, options, say)

    if script is None:
        report.skip(
            "Words against a script: no script was given, so missing, changed or repeated "
            "lines cannot be noticed."
        )
    if not names:
        report.skip("Names and web addresses: no names file was given.")
    report.skip("Pronunciation: only your ears can judge how a word is said.")
    report.skip(
        "Loudness, flashing, black or frozen pictures and platform safe areas: use a tool made "
        "for those."
    )
    return report


def _check_speech(report, info, script, names, options, say) -> None:
    wants_words = script is not None and bool(script.words)
    if not options.speech:
        report.skip("Spoken words: switched off.")
        return
    if info.audio is None:
        if wants_words:
            report.add(Finding(
                id="no-speech-heard", level="likely-wrong", title="The film has no sound",
                detail="The script has spoken words, but the file has no sound track.",
                howToFix="Export the film again with its voice track.", start=0.0,
            ))
        report.skip("Spoken words: the film has no sound track.")
        return

    say("listening")
    audio = media_tools.read_audio(info.path)
    if audio.size == 0:
        report.incomplete = True
        report.skip("Spoken words: the sound could not be decoded.")
        return
    if level_db(audio) < -60:
        report.add(Finding(
            id="sound-silent", level="likely-wrong" if wants_words else "please-check",
            title="The sound track is silent",
            detail="There is a sound track but nothing can be heard on it.",
            howToFix="Check the audio tracks of the edit and export again.", start=0.0,
        ))
        report.skip("Spoken words: the sound track is silent.")
        return
    try:
        model = options.model or default_model(options.language)
        say(f"loading the speech model ({model})")
        recogniser = Recogniser(model, options.language, options.threads)
        say("listening")
        heard = recogniser.words(audio)
    except Exception as error:  # a missing model must not hide the other checks
        report.incomplete = True
        report.skip(f"Spoken words: the speech model could not run ({error}).")
        return
    report.heard = heard
    report.facts["speech model"] = os.path.basename(os.path.normpath(model))

    if wants_words:
        def relisten(start, end):
            piece = audio[int(start * media_tools.SAMPLE_RATE):int(end * media_tools.SAMPLE_RATE)]
            return recogniser.words(piece, vad=False, offset=start)

        sound = _listen_again(report, audio, options, say)
        comparison = Comparison(script, heard, names, audio, relisten, sound)
        report.add(*comparison.findings())
        report.heard = comparison.heard  # with what the second listen added
        if sound is not None:
            report.facts["listeners"] = f"2; {comparison.settled} doubt(s) of the first settled by the second"
    else:
        if names:
            report.add(*names_without_script(heard, names, audio))
        if cut_at_end(audio, heard):
            report.add(Finding(
                id="ending-cut-off", level="please-check",
                title="The sound is cut off while someone is speaking",
                detail="The film stops in the middle of speech, so the last word may be clipped.",
                evidence=f'last word heard: "{heard[-1].text}"',
                howToFix="Add at least half a second of picture and sound after the last word.",
                start=audio.size / media_tools.SAMPLE_RATE,
            ))


def _listen_again(report, audio, options, say):
    """What the second listener makes of the film, or None."""
    if not options.second:
        report.skip("Second listener: switched off, so expect more false alarms.")
        return None
    if options.language != "en":
        report.skip("Second listener: it only knows English, so expect more false alarms.")
        return None
    try:
        from .fit import SecondListener

        say("listening with the second model")
        return SecondListener(threads=options.threads).listen(audio)
    except Exception as error:  # the first listener's findings still count
        report.skip(f"Second listener: it could not run, so expect more false alarms ({error}).")
        return None


def _check_screen(report, info, script, names, options, say) -> None:
    if not options.screen:
        report.skip("On-screen words: switched off.")
        return
    if info.video is None:
        report.skip("On-screen words: the file has no picture.")
        return
    try:
        from .screen import read_screen

        say("reading the screen")
        texts, _ = read_screen(info.path, info.video.width, info.video.height, progress=say)
    except Exception as error:
        report.incomplete = True
        report.skip(f"On-screen words: the text reader could not run ({error}).")
        return
    report.screen_texts = texts
    findings = onscreen.check(texts, script, names, report.heard)
    soften_by_captions(report.findings, texts)
    report.add(*findings)
    for finding in findings:
        if finding.id == "lettering-not-judged":
            report.skip("Spelling of small, moving or handwritten lettering inside the scene: "
                        f"{len(finding.words)} piece(s), listed in a note.")


__all__ = ["check", "Options", "CannotCheck", "read_text", "NOTE"]
