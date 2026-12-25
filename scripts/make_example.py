"""Make the example film: a short advert with three faults planted in it.

    python scripts/make_example.py out/example

The voice leaves out a line of examples/script.txt, and the picture misspells
the shop name and one word of the title. Needs ffmpeg and a voice (see tests/scenarios.py).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from films import captioned_film  # noqa: E402
from scenarios import soundtrack  # noqa: E402


def main(folder: str) -> None:
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    lines = [
        "Good morning from Lemon Wagon.",
        "We squeeze every glass while you wait.",
        "A large cup is only twenty rand.",
    ]
    sound, seconds = soundtrack(lines, out)
    captioned_film(
        out / "lemon-wagon.mp4",
        [
            ("Lemon Wagom", 0.2, seconds, 0.12),
            ("Fresh juice every mroning", 0.4, seconds * 0.55, 0.45),
            ("Large cup R20", seconds * 0.6, seconds, 0.62),
            ("lemonwagon.example", seconds * 0.65, seconds, 0.84),
        ],
        seconds, sound,
    )
    print(out / "lemon-wagon.mp4")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out/example")
