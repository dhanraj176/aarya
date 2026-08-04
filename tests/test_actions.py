import sys
sys.stdout.reconfigure(encoding='utf-8')
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from intents import parse_intent
from actions import handle_intent

tests = [
    "रमेश के लिए 2 इंच पाइप 5 किलो का बिल बनाओ",
    "सुरेश का 500 उधार लिख दो",
    "रमेश का बकाया कितना है",
    "नमस्ते AARYA",
]

for t in tests:
    print("=" * 60)
    print(f"Input : {t}")
    intent = parse_intent(t)
    print(f"Intent: {intent}")
    result = handle_intent(intent)
    print(f"Result: {result}")
    if result:
        print(f"AARYA : {result.get('message', '—')}")

print("\n" + "=" * 60)
print("✅ test_actions done")
