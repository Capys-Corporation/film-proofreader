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
| NVIDIA [parakeet-tdt_ctc-110m](https://huggingface.co/nvidia/parakeet-tdt_ctc-110m) by NVIDIA NeMo and Suno.ai, the second listener. Changed: its CTC part only, converted to ONNX with 8-bit weights by the [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) project | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): name the makers if you pass it on | downloaded from a sherpa-onnx release on GitHub on first use, checked against a fingerprint; not part of this repository |
| Silero voice activity detector | MIT | inside the faster-whisper package |
| PP-OCR text detection and recognition models | Apache-2.0, copyright the PaddleOCR authors (Baidu) | inside the RapidOCR package |

## Data in this repository

`src/film_proofreader/data/words.txt.gz` is an English word list made from [SCOWL](http://wordlist.aspell.net/) (size 70, American and British), copyright Kevin Atkinson and others. Its full notice, which allows use and redistribution, is in [SCOWL-COPYRIGHT.txt](src/film_proofreader/data/SCOWL-COPYRIGHT.txt). `scripts/make_wordlist.py` rebuilds it.

Versions read on Linux, Python 3.12.

## Installed with film-proofreader

| Package | Version tried | Licence as the package states it |
|---|---|---|
| anyio | 4.16.0 | MIT |
| av | 19.1.0 | BSD-3-Clause |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| colorlog | 6.12.0 | MIT License |
| ctranslate2 | 4.9.5 | MIT |
| faster-whisper | 1.2.1 | MIT License |
| filelock | 4.7.0 | MIT |
| flatbuffers | 26.12.11 | Apache 2.0 |
| fsspec | 2026.9.0 | BSD-3-Clause |
| h11 | 0.16.0 | MIT License |
| hf-xet | 1.8.2 | Apache-2.0 |
| httpcore2 | 2.18.2 | BSD-3-Clause |
| httpx2 | 2.18.2 | BSD-3-Clause |
| huggingface_hub | 2.8.0 | Apache Software License |
| idna | 3.22 | BSD-3-Clause |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| omegaconf | 2.4.0 | BSD License |
| onnxruntime | 1.32.0 | MIT License |
| opencv-python-headless | 5.1.0.95 | Apache Software License |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pillow | 13.0.0 | MIT-CMU |
| protobuf | 7.37.1 | BSD-3-Clause |
| pyclipper | 1.4.0 | MIT License |
| PyYAML | 6.0.5 | MIT License |
| rapidocr | 3.10.1 | Apache-2.0 |
| requests | 2.34.2 | Apache Software License |
| shapely | 2.2.0 | BSD-3-Clause |
| six | 1.17.0 | MIT License |
| tokenizers | 0.23.3 | Apache Software License |
| tqdm | 4.70.2 | MPL-2.0 AND MIT |
| truststore | 0.10.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.1 | MIT |

## Added by the `mcp` extra

| Package | Version tried | Licence as the package states it |
|---|---|---|
| annotated-types | 0.8.0 | MIT |
| attrs | 26.1.0 | MIT |
| cffi | 2.1.1 | MIT-0 |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| httpx-sse | 0.4.3 | MIT |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| mcp | 1.30.0 | MIT License |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| PyJWT | 2.15.1 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.37 | Apache-2.0 |
| referencing | 0.37.0 | MIT |
| rpds-py | 2026.12.2 | MIT |
| sse-starlette | 4.0.1 | BSD-3-Clause |
| starlette | 1.11.2 | BSD-3-Clause |
| typing-inspection | 0.4.5 | MIT |
| uvicorn | 0.58.0 | BSD-3-Clause |

## Added by the `test` extra (development only)

| Package | Version tried | Licence as the package states it |
|---|---|---|
| iniconfig | 2.3.1 | MIT |
| pluggy | 1.7.0 | MIT License |
| Pygments | 2.21.1 | BSD-2-Clause |
| pytest | 9.2.0 | MIT |
