"""Speech-to-text: faster-whisper with Hindi decoding tuned for latency.

Model is loaded lazily on first use so importing this module stays cheap
(tests and the intent/DB layers never pay the model-load cost).
"""
import threading
import time

import numpy as np

from config import WHISPER_MODEL
from vad import save_audio

_model = None


def load_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        start = time.time()
        print(f"Loading Whisper {WHISPER_MODEL}...")
        _model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
        print(f"      Loaded in {time.time()-start:.1f}s")
    return _model


def transcribe(audio, save_path=None):
    """Transcribe from numpy array directly (no file-read overhead).
    Optionally saves WAV to save_path after transcript is ready.
    Uses beam_size=1 (greedy) + vad_filter for maximum speed.

    Returns (text, is_uncertain).
    """
    model = load_model()
    print("👂 Transcribing...")
    start = time.time()

    # Convert int16 → float32 normalised [-1, 1] for faster-whisper numpy input
    audio_f32 = audio.flatten().astype(np.float32) / 32768.0

    segments, info = model.transcribe(
        audio_f32,
        language="hi",
        beam_size=1,           # greedy decoding — ~3x faster than beam=5
        vad_filter=True,       # skip silent regions internally
        vad_parameters={"threshold": 0.4, "min_silence_duration_ms": 300},
    )
    segments = list(segments)
    text = " ".join([seg.text for seg in segments]).strip()

    if segments:
        avg_conf = sum(seg.avg_logprob for seg in segments) / len(segments)
    else:
        avg_conf = -10.0

    print(f"   ({time.time()-start:.1f}s) You said: {text}")
    print(f"   [Confidence: {avg_conf:.2f}]")

    # Save WAV after transcript is already in flight (non-blocking)
    if save_path:
        threading.Thread(target=save_audio, args=(audio, save_path), daemon=True).start()

    if avg_conf < -1.0:
        print("   ⚠️ Low confidence — AARYA will ask to repeat")
        return text, True
    return text, False
