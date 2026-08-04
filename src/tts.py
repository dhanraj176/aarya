"""Text-to-speech: Kokoro Hindi voice, with a streaming mode that overlaps
synthesis and playback so the first sentence plays ~2s after the transcript
instead of waiting for the full reply (~5s sequential).

Kokoro/pygame are initialized lazily on first use.
"""
import os
import queue
import threading
import time

import soundfile as sf

from config import KOKORO_VOICE

_kokoro = None
_mixer_ready = False


def load_tts(warmup=True):
    global _kokoro, _mixer_ready
    if _kokoro is None:
        import espeakng_loader
        os.environ['PHONEMIZER_ESPEAK_LIBRARY'] = espeakng_loader.get_library_path()
        os.environ['PHONEMIZER_ESPEAK_PATH'] = espeakng_loader.get_library_path()
        from kokoro import KPipeline
        start = time.time()
        print(f"Loading Kokoro {KOKORO_VOICE}...")
        _kokoro = KPipeline(lang_code='h')
        print(f"      Loaded in {time.time()-start:.1f}s")
        if warmup:
            start = time.time()
            print("Warming up Kokoro...")
            for _ in _kokoro("नमस्ते", voice=KOKORO_VOICE, speed=1.0):
                break
            print(f"      Warmed in {time.time()-start:.1f}s")
    if not _mixer_ready:
        import pygame
        pygame.mixer.init()
        _mixer_ready = True
    return _kokoro


def speak(text, output_path):
    """Generate Hindi audio using Kokoro, save and play (blocking)."""
    import pygame
    kokoro = load_tts()
    print("👄 Speaking...")
    start = time.time()
    generator = kokoro(text, voice=KOKORO_VOICE, speed=1.0)

    for i, (gs, ps, audio) in enumerate(generator):
        sf.write(output_path, audio, 24000)
        break

    print(f"   ({time.time()-start:.1f}s) Audio saved.")

    pygame.mixer.music.load(output_path)
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        time.sleep(0.1)


class SentenceStreamer:
    """Sentence-level TTS pipeline: feed sentences as the LLM streams them;
    a synth worker turns each into audio, a playback worker plays chunks as
    they become ready. Call close() after the final sentence, then wait().
    """

    def __init__(self, output_path_base):
        import pygame
        self._pygame = pygame
        self._kokoro = load_tts()
        self._base = output_path_base
        self._sentence_q = queue.Queue()   # sentences → synthesiser
        self._audio_q = queue.Queue()      # ready audio paths → playback
        self._done = threading.Event()
        self._synth = threading.Thread(target=self._synth_worker, daemon=True)
        self._play = threading.Thread(target=self._playback_worker, daemon=True)
        self._synth.start()
        self._play.start()

    def feed(self, sentence):
        s = sentence.strip()
        if s:
            self._sentence_q.put(s)

    def close(self):
        self._sentence_q.put(None)  # sentinel — no more sentences

    def wait(self, timeout=30):
        self._done.wait(timeout=timeout)
        self._synth.join(timeout=5)

    def _synth_worker(self):
        idx = 0
        while True:
            sentence = self._sentence_q.get()
            if sentence is None:           # sentinel — done
                self._audio_q.put(None)
                break
            path = (self._base if idx == 0
                    else self._base.replace('.wav', f'_{idx}.wav'))
            try:
                gen = self._kokoro(sentence, voice=KOKORO_VOICE, speed=1.0)
                for _, _, aud in gen:
                    sf.write(path, aud, 24000)
                    self._audio_q.put(path)
                    break
            except Exception as e:
                print(f"\n   [TTS error: {e}]", flush=True)
            idx += 1

    def _playback_worker(self):
        first = True
        while True:
            try:
                path = self._audio_q.get(timeout=15)
            except queue.Empty:
                break
            if path is None:
                break
            if first:
                print(f"\n   🔊 First audio!", flush=True)
                first = False
            self._pygame.mixer.music.load(path)
            self._pygame.mixer.music.play()
            while self._pygame.mixer.music.get_busy():
                time.sleep(0.05)
        self._done.set()
