"""AARYA main voice loop.

Turn flow: mic (RMS VAD) → faster-whisper STT → name/number cleanup →
intent parse (regex fast-path, LLM otherwise) → DB action, or streamed
LLM reply with sentence-level TTS overlap → Kokoro playback.

Run:  python pipeline.py
Requires: a microphone, Ollama serving the aarya-7b model (models/README.md),
and a seeded database (demo/seed_demo_db.py).
"""
import re
import sys
import time

sys.stdout.reconfigure(encoding='utf-8')

from config import LOGS_DIR
from vad import record_audio_smart
from stt import transcribe, load_model
from tts import speak, load_tts, SentenceStreamer
from llm import stream_chat
from intents import parse_intent
from actions import handle_intent
from hindi_numbers import convert_hindi_numbers
from name_corrector import correct_names


def think_and_speak(user_text, conversation_history, output_path_base):
    """Stream LLM tokens → sentence-level TTS → play.
    Sentence 0 starts playing ~2s after transcript (vs ~5s sequential).
    Returns full reply text for conversation history.
    """
    streamer = SentenceStreamer(output_path_base)
    full_reply = ""
    sentence_buf = ""
    llm_start = time.time()
    print("🧠 AARYA: ", end="", flush=True)

    for token in stream_chat(user_text, conversation_history):
        full_reply += token
        sentence_buf += token
        print(token, end="", flush=True)
        # Flush to TTS at sentence boundary (Hindi ।, English . ? !)
        if re.search(r'[।.?!]\s*$', sentence_buf.strip()):
            streamer.feed(sentence_buf)
            sentence_buf = ""

    print(f"\n   ({time.time()-llm_start:.1f}s) LLM done", flush=True)

    # Push any remaining partial sentence
    streamer.feed(sentence_buf)
    streamer.close()
    streamer.wait()
    return full_reply.strip()


def main():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("AARYA - Loading models...")
    print("=" * 60)
    load_model()   # Whisper
    load_tts()     # Kokoro + warmup + audio mixer
    print("\n✅ AARYA ready! Press ENTER to talk, Ctrl+C to exit.\n")

    conversation = []
    turn = 0
    try:
        while True:
            turn += 1
            print("\n" + "─" * 60)
            input(f"Turn {turn}: Press ENTER to speak...")
            t_start = time.time()

            # 1. Record
            mic_path = str(LOGS_DIR / f"turn_{turn}_user.wav")
            audio = record_audio_smart()
            t_record_done = time.time()

            # 2. Transcribe directly from numpy array; WAV save happens in background
            user_text, is_uncertain = transcribe(audio, save_path=mic_path)
            t_transcribe_done = time.time()
            if not user_text or len(user_text) < 2:
                print("⚠️  No speech detected. Try again.")
                turn -= 1
                continue

            # 3. Parse intent, run database action, or fall back to LLM
            aarya_path = str(LOGS_DIR / f"turn_{turn}_aarya.wav")
            if is_uncertain or len(user_text) < 3:
                reply = "माफ़ कीजिए जी, आपकी आवाज़ साफ़ नहीं आई। फिर से बोलिए?"
                print(f"🧠 AARYA: {reply}")
                t_intent_done = t_action_done = time.time()
                speak(reply, aarya_path)
            else:
                # Pre-process: fix misheared names then convert number words to digits
                cleaned_text = correct_names(user_text)
                cleaned_text = convert_hindi_numbers(cleaned_text)
                if cleaned_text != user_text:
                    print(f"   [Cleaned: {cleaned_text}]")

                intent_data = parse_intent(cleaned_text)
                t_intent_done = time.time()
                print(f"   [Intent: {intent_data.get('intent')}]")
                action_result = handle_intent(intent_data)
                t_action_done = time.time()
                if action_result and action_result.get("success"):
                    reply = action_result["message"]
                    print(f"🧠 AARYA (action): {reply}")
                    speak(reply, aarya_path)       # short action reply — simple TTS
                else:
                    # LLM path: streaming TTS (first sentence plays ~2s after transcript)
                    reply = think_and_speak(cleaned_text, conversation, aarya_path)

            t_total = time.time()
            print(f"⏱  record={t_record_done-t_start:.1f}s  "
                  f"transcribe={t_transcribe_done-t_record_done:.1f}s  "
                  f"intent={t_intent_done-t_transcribe_done:.1f}s  "
                  f"action={t_action_done-t_intent_done:.1f}s  "
                  f"total={t_total-t_start:.1f}s", flush=True)

            # 4. Update history (keep last 5 turns)
            conversation.append({"role": "user", "content": user_text})
            conversation.append({"role": "assistant", "content": reply})
            conversation = conversation[-10:]  # Keep last 5 exchanges

            print("─" * 60)

    except KeyboardInterrupt:
        print("\n\nGoodbye! AARYA shutting down.")
        import pygame
        pygame.mixer.quit()


if __name__ == "__main__":
    main()
