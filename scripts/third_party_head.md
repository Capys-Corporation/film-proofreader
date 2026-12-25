# Third-party software and data

film-proofreader is MIT licensed. It does not copy other projects' code into this repository. When you install it, `pip` fetches the packages listed below, each under its own licence. This project ships no container image, installer or bundle of them.

## Read these before you redistribute anything

Some installed packages carry parts with stronger conditions than their own licence line suggests. They do not affect using film-proofreader on your own computer or runner. They do matter if you package it with its dependencies and give that to other people.

- **PyAV (`av`)**, pulled in by faster-whisper, ships FFmpeg libraries inside its wheels, built with GPL parts such as x264 and x265. film-proofreader decodes sound with your own `ffmpeg` program, but faster-whisper still imports PyAV.
- **OpenCV (`opencv-python-headless`)**, pulled in by RapidOCR, ships FFmpeg libraries (LGPL) and other third-party libraries inside its wheels; see its `LICENSE-3RD-PARTY.txt`.
- **NumPy** and **Shapely** wheels include libraries such as OpenBLAS (BSD), GCC runtime libraries (GPL with the runtime exception) and GEOS (LGPL).

## Separate programs you install yourself

| Program | Licence | Used for |
|---|---|---|
| FFmpeg (`ffmpeg`, `ffprobe`) | LGPL 2.1 or later, or GPL, depending on how your copy was built | decoding the film; run as a separate program |

## Models

| Model | Licence | Where it comes from |
|---|---|---|
| Whisper small.en and small, converted for CTranslate2 | MIT | downloaded from Hugging Face on first use (`Systran/faster-whisper-small.en`, `Systran/faster-whisper-small`), checked against a fingerprint |
| Silero voice activity detector | MIT | inside the faster-whisper package |
| PP-OCR text detection and recognition models | Apache-2.0, copyright the PaddleOCR authors (Baidu) | inside the RapidOCR package |

## Data in this repository

`src/film_proofreader/data/words.txt.gz` is an English word list made from [SCOWL](http://wordlist.aspell.net/) (size 70, American and British), copyright Kevin Atkinson and others. Its full notice, which allows use and redistribution, is in [SCOWL-COPYRIGHT.txt](src/film_proofreader/data/SCOWL-COPYRIGHT.txt). `scripts/make_wordlist.py` rebuilds it.
