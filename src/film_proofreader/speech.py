"""Speech to words with times, using faster-whisper on the CPU.

The recogniser is never shown the script or the names file: telling it what to
expect would make it "hear" the right words even when they are not said.
"""

from __future__ import annotations

import io
import os
import wave
from dataclasses import dataclass

import numpy as np

from . import models
from .media import SAMPLE_RATE


@dataclass
class Word:
    text: str
    start: float
    end: float
    prob: float = 1.0


def _quiet_libraries() -> None:
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    try:
        import onnxruntime

        onnxruntime.disable_telemetry_events()
        onnxruntime.set_default_logger_severity(3)
    except Exception:  # pragma: no cover - optional
        pass


class Recogniser:
    def __init__(self, model: str = "", language: str = "en", threads: int = 0):
        _quiet_libraries()
        from faster_whisper import WhisperModel

        self.language = None if language == "auto" else language
        self.name = model or models.default_model(language)
        if self.name in models.KNOWN:
            model = str(models.ensure(self.name))  # our own copy, fingerprint checked
        else:
            model = self.name
        threads = threads or os.cpu_count() or 4
        options = dict(device="cpu", compute_type="int8", cpu_threads=threads)
        try:
            # Use a model that is already on this computer without asking the network.
            self.model = WhisperModel(model, local_files_only=True, **options)
        except Exception:
            self.model = WhisperModel(model, **options)

    def words(self, audio: np.ndarray, vad: bool = True, offset: float = 0.0) -> list:
        if audio.size < SAMPLE_RATE // 10:
            return []
        segments, _ = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=5,
            word_timestamps=True,
            vad_filter=vad,
            vad_parameters=dict(min_silence_duration_ms=500, speech_pad_ms=300) if vad else None,
            condition_on_previous_text=False,
        )
        out = []
        for segment in segments:
            if segment.no_speech_prob > 0.6 and segment.avg_logprob < -1.0:
                continue  # most likely music or noise
            for word in segment.words or []:
                text = word.word.strip()
                if text:
                    out.append(Word(text, word.start + offset, word.end + offset, word.probability))
        return out


def clip_wav(audio: np.ndarray, start: float, end: float, padding: float = 0.6) -> bytes:
    """A short piece of the sound as a WAV file."""
    first = max(0, int((start - padding) * SAMPLE_RATE))
    last = min(audio.size, int((end + padding) * SAMPLE_RATE))
    samples = (np.clip(audio[first:last], -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(samples.tobytes())
    return buffer.getvalue()


def level_db(audio: np.ndarray) -> float:
    if audio.size == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))
    return 20 * np.log10(max(rms, 1e-6))
