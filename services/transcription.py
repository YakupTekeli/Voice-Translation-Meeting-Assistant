"""English speech recognition (ASR) for meeting audio.

The browser records the microphone, cuts the stream at pauses and sends each
speech segment as a 16 kHz mono 16-bit WAV file. This module turns one segment
into English text with faster-whisper, a free and open-source Whisper runtime
that runs on the CPU (int8) without a GPU or an API key.

Model: Whisper ``base.en`` by default (English-only, ~145 MB, downloaded from
Hugging Face on first use). Set the WHISPER_MODEL environment variable to try
another size, e.g. ``tiny.en`` (faster) or ``small.en`` (more accurate).
"""
from __future__ import annotations

import io
import os
import re
import threading
import time
import wave

import numpy as np

SAMPLE_RATE = 16000
MODEL_NAME = os.environ.get("WHISPER_MODEL", "base.en")

# Phrases Whisper is known to invent on silence or background noise.
_HALLUCINATION = re.compile(
    r"^(thanks? (you )?for watching|thank you\.?|you|bye\.?|\[.*\]|\(.*\)|\.+)$",
    re.IGNORECASE,
)


class EnglishTranscriber:
    """Loads the Whisper model once and transcribes speech segments one by one."""

    def __init__(self, model_name: str = MODEL_NAME) -> None:
        from faster_whisper import WhisperModel

        self.model_name = model_name
        self.model = WhisperModel(model_name, device="cpu", compute_type="int8")
        self._lock = threading.Lock()  # one segment at a time keeps the order stable
        self.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32))  # warm-up

    def transcribe(self, audio: np.ndarray) -> str:
        """Return the English text spoken in ``audio`` (float32, 16 kHz, mono)."""
        if audio.size < SAMPLE_RATE // 4:  # shorter than 0.25 s: nothing to recognize
            return ""
        with self._lock:
            segments, _ = self.model.transcribe(
                audio,
                language="en",
                beam_size=1,
                vad_filter=True,  # skip silence inside the segment (Silero VAD)
                condition_on_previous_text=False,  # avoids repeated phrases
                no_speech_threshold=0.6,
            )
            # Keep only confident speech: on background noise Whisper invents
            # plausible sentences with a low log-probability or a high no-speech score.
            parts = [
                s.text.strip() for s in segments
                if s.no_speech_prob < 0.5 and s.avg_logprob > -0.8 and s.compression_ratio < 2.4
            ]
        text = re.sub(r"\s+", " ", " ".join(parts)).strip()
        if _HALLUCINATION.match(text):
            return ""
        return text


def read_wav(data: bytes) -> np.ndarray:
    """Decode a 16-bit PCM WAV file into float32 samples at 16 kHz mono."""
    with wave.open(io.BytesIO(data)) as wav:
        if wav.getsampwidth() != 2:
            raise ValueError("Expected 16-bit PCM audio")
        rate, channels = wav.getframerate(), wav.getnchannels()
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    audio = samples.astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    if rate != SAMPLE_RATE:  # linear resampling is enough for speech
        n = int(len(audio) * SAMPLE_RATE / rate)
        audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio)
        audio = audio.astype(np.float32)
    return audio


class MeetingTranscript:
    """Numbered English segments of the current meeting.

    Each segment is a dict with ``segment_id`` (1, 2, 3, ... in speaking order)
    and ``english_text``. Silent or empty segments are not numbered.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.started_at = time.strftime("%Y-%m-%dT%H:%M:%S")
            self.segments: list[dict] = []

    def add(self, english_text: str, duration_s: float) -> dict:
        with self._lock:
            segment = {
                "segment_id": len(self.segments) + 1,
                "english_text": english_text,
                "duration_s": round(duration_s, 2),
            }
            self.segments.append(segment)
            return segment

    def to_dict(self) -> dict:
        with self._lock:
            return {"meeting_started": self.started_at, "segments": list(self.segments)}


def transcribe_wav(transcriber: EnglishTranscriber, transcript: MeetingTranscript,
                   data: bytes) -> dict | None:
    """Transcribe one WAV segment and add it to the meeting.

    Returns ``{"segment_id", "english_text", "duration_s", "asr_ms"}``, or None
    when the segment held no recognizable speech.
    """
    audio = read_wav(data)
    started = time.perf_counter()
    text = transcriber.transcribe(audio)
    if not text:
        return None
    segment = transcript.add(text, len(audio) / SAMPLE_RATE)
    return {**segment, "asr_ms": round((time.perf_counter() - started) * 1000)}
