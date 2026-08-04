"""Voice activity detection: record from the mic until the speaker stops.

RMS-amplitude VAD over 100 ms chunks — deliberately simple and dependency-free
(no webrtcvad/silero here; faster-whisper applies its own Silero VAD filter
during transcription, see stt.py).
"""
import numpy as np
import sounddevice as sd
from scipy.io.wavfile import write as wav_write

from config import SAMPLE_RATE, MAX_RECORD_SECONDS, SILENCE_THRESHOLD, SILENCE_DURATION


def record_audio_smart(max_seconds=MAX_RECORD_SECONDS,
                       silence_threshold=SILENCE_THRESHOLD,
                       silence_duration=SILENCE_DURATION):
    """Record until the user stops speaking (VAD-based).

    Streams in 100 ms chunks, measures RMS amplitude per chunk.
    Stops when silence_duration consecutive seconds of quiet are detected
    after speech has begun, or when max_seconds is reached.
    """
    print(f"🎤 Listening (stops after {silence_duration}s silence)...")

    chunk_duration = 0.1                            # 100 ms per chunk
    chunk_size     = int(SAMPLE_RATE * chunk_duration)
    silence_needed = int(silence_duration / chunk_duration)  # chunks

    audio_chunks    = []
    silence_count   = 0
    speech_detected = False
    elapsed         = 0.0

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1,
                        dtype='int16', blocksize=chunk_size) as stream:
        while elapsed < max_seconds:
            chunk, _ = stream.read(chunk_size)
            flat = chunk.flatten()
            audio_chunks.append(flat)
            elapsed += chunk_duration

            rms = np.sqrt(np.mean(flat.astype(np.float64) ** 2))

            if rms > silence_threshold:
                speech_detected = True
                silence_count   = 0
            elif speech_detected:
                silence_count += 1
                if silence_count >= silence_needed:
                    print(f"   Silence detected — done ({elapsed:.1f}s total).")
                    break
        else:
            print(f"   Max time reached ({max_seconds}s).")

    return np.concatenate(audio_chunks).reshape(-1, 1)


def save_audio(audio, path):
    """Save numpy audio to WAV file (background-safe)."""
    wav_write(path, SAMPLE_RATE, audio)
