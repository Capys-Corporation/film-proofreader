"""Fetch the speech models: over https, to a known size, checked by fingerprint.

The two Whisper models are pinned to one revision of their repository on Hugging
Face. The second listener comes as one archive from a GitHub release. Each file
must match the size and SHA-256 written here. Any other model name is passed to
faster-whisper, which downloads it without this check.
"""

from __future__ import annotations

import hashlib
import os
import sys
import tarfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

HOST = "https://huggingface.co"
TRIES = 20


class DownloadError(RuntimeError):
    pass


@dataclass(frozen=True)
class Model:
    repository: str
    revision: str
    files: tuple  # (name, size in bytes, sha256)


KNOWN = {
    "small.en": Model("Systran/faster-whisper-small.en", "d1d751a5f8271d482d14ca55d9e2deeebbae577f", (
        ("config.json", 2657, "666a9605530ac1f61fa8177f3702b4dacec9966749e42610839fcc32661d5fae"),
        ("tokenizer.json", 2128466, "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df"),
        ("vocabulary.txt", 422309, "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf"),
        ("model.bin", 483545366, "62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a"),
    )),
    "small": Model("Systran/faster-whisper-small", "536b0662742c02347bc0e980a01041f333bce120", (
        ("config.json", 2370, "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"),
        ("tokenizer.json", 2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
        ("vocabulary.txt", 459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
        ("model.bin", 483546902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
    )),
}


@dataclass(frozen=True)
class Archive:
    """Files taken by name out of one downloaded .tar.bz2; nothing else is unpacked."""

    url: str
    size: int
    sha256: str
    inside: str  # the folder in the archive
    files: tuple  # (name, size in bytes, sha256)


# NVIDIA parakeet-tdt_ctc-110m (CC BY 4.0), its CTC part, converted to ONNX with
# whole numbers for weights by the sherpa-onnx project.
SECOND = Archive(
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
    "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8.tar.bz2",
    104337827, "17f945007b52ccd8b7200ffc7c5652e9e8e961dfdf479cefcabd06cf5703630b",
    "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8", (
        ("model.int8.onnx", 131652171, "9177a9146cf32ee0cc8152276ef95116f312018d316be37ccf57f7efea81fc1a"),
        ("tokens.txt", 9953, "450e56bd2f036fe5b6aa821865838cc5aa9d8b0106134ce9a9ba0664abe6cd10"),
    ))


def default_model(language: str) -> str:
    return "small.en" if language == "en" else "small"


def cache_root() -> Path:
    base = os.environ.get("FILM_PROOFREADER_CACHE")
    if base:
        return Path(base)
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "film-proofreader" / "models"


class HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        if not new_url.lower().startswith("https://"):
            raise DownloadError("the download was redirected away from https")
        return super().redirect_request(request, fp, code, message, headers, new_url)


def open_url(url: str, start: int):
    """Return (stream, position the stream starts at)."""
    if not url.lower().startswith("https://"):
        raise DownloadError("models are only downloaded over https")
    request = urllib.request.Request(url, headers={"User-Agent": "film-proofreader"})
    if start:
        request.add_header("Range", f"bytes={start}-")
    response = urllib.request.build_opener(HttpsOnly).open(request, timeout=60)
    return response, start if response.status == 206 else 0


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(url: str, target: Path, size: int, sha256: str, opener, say) -> None:
    part = target.with_name(target.name + ".part")
    for attempt in range(TRIES):
        have = part.stat().st_size if part.exists() else 0
        if have >= size:
            break
        try:
            stream, have = opener(url, have)
            with stream, open(part, "ab" if have else "wb") as out:
                while block := stream.read(1 << 16):
                    have += len(block)
                    if have > size:
                        break
                    out.write(block)
                    say(f"downloading the speech model, {target.name} {have * 100 // size}%")
        except (OSError, urllib.error.URLError) as error:
            if attempt == TRIES - 1:
                raise DownloadError(f"could not download {target.name}: {error}") from error
            continue
        if have > size:
            part.unlink()
            raise DownloadError(f"{target.name} is larger than expected; nothing was kept")
        if have == size:
            break
    if not part.exists() or part.stat().st_size != size:
        raise DownloadError(f"{target.name} did not arrive completely; run again to carry on")
    if _sha256(part) != sha256:
        part.unlink()
        raise DownloadError(f"{target.name} does not match its fingerprint; nothing was kept")
    os.replace(part, target)


def fetch(name: str, model: Model, root: Path, opener=open_url, say=lambda message: None) -> Path:
    folder = Path(root) / f"{name}-{model.revision[:12]}"
    folder.mkdir(parents=True, exist_ok=True)
    for filename, size, sha256 in model.files:
        target = folder / filename
        if target.is_file() and target.stat().st_size == size:
            continue
        url = f"{HOST}/{model.repository}/resolve/{model.revision}/{filename}"
        _download(url, target, size, sha256, opener, say)
    return folder


def fetch_archive(archive: Archive, root: Path, opener=open_url, say=lambda message: None) -> Path:
    folder = Path(root) / f"second-{archive.sha256[:12]}"
    if all((folder / n).is_file() and (folder / n).stat().st_size == size for n, size, _ in archive.files):
        return folder
    folder.mkdir(parents=True, exist_ok=True)
    packed = folder / "download.tar.bz2"
    _download(archive.url, packed, archive.size, archive.sha256, opener, say)
    with tarfile.open(packed, "r:bz2") as tar:
        members = {m.name.removeprefix("./"): m for m in tar if m.isfile()}
        for name, size, sha256 in archive.files:
            member = members.get(f"{archive.inside}/{name}")
            if member is None or member.size != size:
                raise DownloadError(f"{name} is not in the download as expected; nothing was kept")
            part = folder / f"{name}.part"
            with tar.extractfile(member) as source, open(part, "wb") as out:
                while block := source.read(1 << 20):
                    out.write(block)
            if _sha256(part) != sha256:
                part.unlink()
                raise DownloadError(f"{name} does not match its fingerprint; nothing was kept")
            os.replace(part, folder / name)
    packed.unlink()
    return folder


def _progress():
    seen = [""]

    def say(message):
        # one line for every tenth, so a CI log stays short
        step = message[:-2]
        if step != seen[0] and message.endswith("0%"):
            seen[0] = step
            print(f"... {message}", file=sys.stderr, flush=True)

    return say


def ensure(name: str) -> Path:
    return fetch(name, KNOWN[name], cache_root(), say=_progress())


def ensure_second() -> Path:
    return fetch_archive(SECOND, cache_root(), say=_progress())
