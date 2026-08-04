"""
test_day12.py — AARYA Day 12 regression test for the 4 failed voice transcripts.
Simulates the full pipeline: correct_names → convert_hindi_numbers → parse_intent → handle_intent
(Skips Whisper recording and Kokoro TTS)
"""
import sys, json
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from hindi_numbers import convert_hindi_numbers
from name_corrector import correct_names
from intents import parse_intent
from actions import handle_intent

DIVIDER = "=" * 64

TRANSCRIPTS = [
    ("T1 — check_stock (noisy preamble)",
     "आ रही है, सिमेंट है क्या?",
     "check_stock"),
    ("T2 — create_invoice (filler + misspelled unit)",
     "अच्छा आरिया दो बेग अल्ट्रा टेक सेमेंट डाल दो",
     "create_invoice"),
    ("T3 — check_balance (possessive form)",
     "रमेश की कितनी उधारी बाकी है",
     "check_balance"),
    ("T4 — add_stock (verb-protected दो + misspelled item)",
     "500 ग्राम टेफलन टेब डाल दो स्टॉक में 12 रुपीस का",
     "add_stock"),
]

print(f"\n{'#'*64}")
print("  AARYA Day 12 — Voice Transcript Pipeline Tests")
print(f"{'#'*64}")

all_passed = True
for (label, raw_transcript, expected_intent) in TRANSCRIPTS:
    print(f"\n{DIVIDER}")
    print(f"  {label}")
    print(f"  Raw      : {raw_transcript}")

    # Simulate aarya_chat.py pre-processing
    cleaned = correct_names(raw_transcript)
    cleaned = convert_hindi_numbers(cleaned)
    if cleaned != raw_transcript:
        print(f"  Cleaned  : {cleaned}")

    intent_data = parse_intent(cleaned)
    actual_intent = intent_data.get("intent")
    fallback_used = intent_data.get("_fallback", False)

    intent_display = json.dumps(intent_data, ensure_ascii=False)
    if len(intent_display) > 120:
        intent_display = intent_display[:120] + "..."
    print(f"  Intent   : {intent_display}")
    print(f"  Fallback : {'YES' if fallback_used else 'no'}")

    result = handle_intent(intent_data)
    if result is None:
        print(f"  Action   : general_chat (no DB action)")
        action_ok = False
    else:
        ok = result.get("success", False)
        print(f"  Action   : {'OK' if ok else 'FAIL'}")
        print(f"  Response : {result['message']}")
        action_ok = ok

    intent_ok = actual_intent == expected_intent
    status = "PASS" if (intent_ok and action_ok) else "FAIL"
    if status == "FAIL":
        all_passed = False
        if not intent_ok:
            print(f"  *** INTENT WRONG: expected={expected_intent} got={actual_intent}")
        if not action_ok:
            print(f"  *** ACTION FAILED")
    print(f"  Result   : {status}")
    print(DIVIDER)

print(f"\n{'#'*64}")
print(f"  Overall: {'ALL PASSED' if all_passed else 'SOME FAILED — see above'}")
print(f"{'#'*64}\n")
