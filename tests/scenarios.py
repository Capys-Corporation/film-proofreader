"""Films with known faults, for measuring what the checker finds.

Needs ffmpeg and one free offline voice. Set FILM_PROOFREADER_VOICE to
"flite:slt" (the default; needs an ffmpeg built with libflite),
"espeak:en-gb" (needs espeak-ng) or "piper:/path/to/voice.onnx" (needs the
piper-tts package and a downloaded voice).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from films import captioned_film, ffmpeg, zero_second_half

RATE = 22_050


def voice() -> str:
    return os.environ.get("FILM_PROOFREADER_VOICE", "flite:slt")


def voice_available() -> bool:
    kind, _, name = voice().partition(":")
    if kind == "flite":
        listed = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True)
        return " flite " in listed.stdout
    if kind == "espeak":
        return bool(shutil.which("espeak-ng"))
    return os.path.isfile(name)


def speak(sentence: str, target: Path) -> np.ndarray:
    """One sentence as 22 kHz mono samples, silence trimmed off both ends."""
    kind, _, name = voice().partition(":")
    raw = target.with_suffix(".raw.wav")
    text = target.with_suffix(".txt")
    text.write_text(sentence, encoding="utf-8")
    if kind == "flite":
        path = str(text).replace("\\", "/").replace(":", "\\:")
        ffmpeg("-f", "lavfi", "-i", f"flite=textfile='{path}':voice={name or 'slt'}", raw)
    elif kind == "espeak":
        subprocess.run(["espeak-ng", "-v", name or "en-gb", "-s", "155", "-w", str(raw), sentence], check=True)
    else:
        subprocess.run([sys.executable, "-m", "piper", "-m", name, "-f", str(raw)],
                       input=sentence.encode(), check=True, capture_output=True)
    ffmpeg("-i", raw, "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le", target)
    with wave.open(str(target), "rb") as handle:
        samples = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2").copy()
    loud = np.flatnonzero(np.abs(samples) > 300)
    return samples[loud[0]:loud[-1] + 1] if loud.size else samples


def soundtrack(sentences: list, folder: Path, cut: float = 0.0, tail: float = 0.9) -> tuple:
    """Join sentences with pauses. cut > 0 removes that much from the last word."""
    pause = np.zeros(int(0.45 * RATE), dtype="<i2")
    pieces = [np.zeros(int(0.3 * RATE), dtype="<i2")]
    for number, sentence in enumerate(sentences):
        if number:
            pieces.append(pause)
        pieces.append(speak(sentence, folder / f"line{number}.wav"))
    if cut:
        pieces[-1] = pieces[-1][: -int(cut * RATE)]
    else:
        pieces.append(np.zeros(int(tail * RATE), dtype="<i2"))
    samples = np.concatenate(pieces)
    target = folder / "voice.wav"
    with wave.open(str(target), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(samples.tobytes())
    return target, samples.size / RATE


@dataclass
class Story:
    key: str
    brand: str
    address: str
    title: str
    offer: str
    lines: list
    swap: tuple  # word in the script, word the voice says instead
    wrong_name: str
    extra: str
    title_typo: str
    brand_typo: str
    price: tuple  # right, wrong


STORIES = [
    Story(
        "juice", "Lemon Wagon", "lemonwagon.example", "Fresh juice every morning", "Large cup R20",
        ["Good morning from Lemon Wagon.", "We squeeze every glass while you wait.",
         "Bring the whole family on Saturday.", "A large cup is only twenty rand."],
        ("Saturday", "Monday"), "Melon Dragon", "Please remember to bring your own bottle with you.",
        "Fresh juice every mroning", "Lemon Wagom", ("R20", "R28"),
    ),
    Story(
        "books", "Paper Kite", "paperkite.example", "Second hand books", "Three books for R100",
        ["Paper Kite is open again.", "Our shelves are full of stories for every age.",
         "Come in and read by the window.", "Take three books home for one hundred rand."],
        ("window", "garden"), "Pepper Night", "We also sell birthday cards and wrapping paper.",
        "Second hand boks", "Paper Kitte", ("R100", "R120"),
    ),
    Story(
        "bikes", "Copper Spoke", "copperspoke.example", "Bicycle repairs while you wait",
        "Service from R250",
        ["Is your bicycle making a strange noise?", "Copper Spoke will fix it the same day.",
         "We check the brakes, the chain and both wheels.", "A full service starts at two hundred and fifty rand."],
        ("brakes", "lights"), "Cobra Smoke", "You can leave your helmet with us as well.",
        "Bicycle repiars while you wait", "Coper Spoke", ("R250", "R205"),
    ),
    Story(
        "class", "Harbour Owl", "harbourowl.example", "Evening maths classes", "First lesson free",
        ["Harbour Owl helps learners with maths.", "Small groups meet every Tuesday evening.",
         "Your first lesson is completely free.", "Book your seat before the end of the month."],
        ("Tuesday", "Thursday"), "Harvest Bowl", "Parents are welcome to sit in and listen.",
        "Evening maths clases", "Harbour Ovvl Tutors", ("free", "free"),
    ),
]


def script_text(story: Story) -> str:
    return "\n".join(story.lines) + "\n"


def names_text(story: Story) -> str:
    return f"{story.brand}\n{story.address}\n"


def captions(story: Story, seconds: float, brand=None, title=None, offer=None, brief=False) -> list:
    out = [
        (brand or story.brand, 0.2, seconds, 0.12),
        (title or story.title, 0.4, seconds * 0.55, 0.45),
        (offer or story.offer, seconds * 0.6, seconds, 0.62),
        (story.address, seconds * 0.65, seconds, 0.84),
    ]
    if brief:
        out.append(("Offer ends this Friday", seconds * 0.3, seconds * 0.3 + 0.3, 0.72))
    return out


# fault name -> ids that count as having found it
EXPECTED = {
    "clean": set(),
    "missing-sentence": {"words-missing"},
    "swapped-word": {"word-heard-differently", "words-changed"},
    "wrong-name": {"name-heard-differently"},
    "repeated-sentence": {"words-repeated", "words-added"},
    "added-sentence": {"words-added"},
    "cut-off-ending": {"ending-cut-off", "words-missing", "word-heard-differently"},
    "misspelt-title": {"screen-word-differs-from-script", "possible-misspelling", "unknown-word-on-screen"},
    "misspelt-name": {"name-misspelt-on-screen"},
    "wrong-price": {"price-not-in-script"},
    "brief-text": {"text-too-brief"},
    "zeroed-half": {"file-blank-stretch"},
}


@dataclass
class Case:
    story: Story
    fault: str

    def applies(self) -> bool:
        return not (self.fault == "wrong-price" and self.story.price[0] == self.story.price[1])

    def build(self, folder: Path) -> Path:
        story, fault = self.story, self.fault
        folder.mkdir(parents=True, exist_ok=True)
        lines = list(story.lines)
        cut = 0.0
        if fault == "missing-sentence":
            del lines[2]
        elif fault == "swapped-word":
            lines = [line.replace(*story.swap) for line in lines]
        elif fault == "wrong-name":
            lines = [line.replace(story.brand, story.wrong_name) for line in lines]
        elif fault == "repeated-sentence":
            lines.insert(2, lines[1])
        elif fault == "added-sentence":
            lines.insert(3, story.extra)
        elif fault == "cut-off-ending":
            cut = 0.3
        sound, seconds = soundtrack(lines, folder, cut=cut)
        options = {}
        if fault == "misspelt-title":
            options["title"] = story.title_typo
        elif fault == "misspelt-name":
            options["brand"] = story.brand_typo
        elif fault == "wrong-price":
            options["offer"] = story.offer.replace(*story.price)
        elif fault == "brief-text":
            options["brief"] = True
        film = captioned_film(folder / "film.mp4", captions(story, seconds, **options), seconds, sound)
        if fault == "zeroed-half":
            return zero_second_half(film, folder / "zeroed.mp4")
        return film


def cases(stories=STORIES, faults=tuple(EXPECTED)) -> list:
    return [c for s in stories for f in faults if (c := Case(s, f)).applies()]
