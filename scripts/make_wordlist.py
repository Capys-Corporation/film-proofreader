"""Rebuild src/film_proofreader/data/words.txt.gz from SCOWL word lists.

Usage: python scripts/make_wordlist.py american-english-large british-english-large

The inputs are the files from the Debian/Ubuntu packages wamerican-large and
wbritish-large (SCOWL size 70).
"""

import gzip
import re
import sys
import unicodedata
from pathlib import Path


def main(paths):
    words = set()
    for path in paths:
        for line in Path(path).read_text("utf-8").splitlines():
            word = unicodedata.normalize("NFKD", line.strip().lower())
            word = "".join(c for c in word if not unicodedata.combining(c))
            word = word.removesuffix("'s")
            if re.fullmatch(r"[a-z][a-z'-]*", word):
                words.add(word)
    target = Path(__file__).resolve().parent.parent / "src/film_proofreader/data/words.txt.gz"
    with gzip.GzipFile(target, "wb", mtime=0) as out:
        out.write("\n".join(sorted(words)).encode("ascii"))
    print(len(words), "words,", target.stat().st_size, "bytes")


if __name__ == "__main__":
    main(sys.argv[1:])
