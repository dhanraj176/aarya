"""
test_day11.py — AARYA Day 11 end-to-end pipeline test (no audio/TTS).
Calls parse_intent -> handle_intent directly for each test case.
"""
import sys
import json
import sqlite3
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from intents import parse_intent
from actions import handle_intent

from config import DB_PATH

DIVIDER = "=" * 60


def db_item_state(item_name):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT name_english, unit, selling_rate, current_stock FROM items "
        "WHERE name_english LIKE ? OR name_hindi LIKE ?",
        (f"%{item_name}%", f"%{item_name}%")
    ).fetchone()
    conn.close()
    if row:
        return f"  DB: {row['name_english']} | rate=₹{row['selling_rate']} | stock={row['current_stock']} {row['unit']}"
    return f"  DB: '{item_name}' — not found in items table"


def run_test(label, user_input, show_db_item=None, show_db_before=False):
    print(f"\n{DIVIDER}")
    print(f"  {label}")
    print(f"  Input : \"{user_input}\"")
    if show_db_item and show_db_before:
        print(f"  Before: {db_item_state(show_db_item).strip()}")
    print()

    intent_data = parse_intent(user_input)
    print(f"  Intent JSON : {json.dumps(intent_data, ensure_ascii=False)}")

    result = handle_intent(intent_data)
    if result is None:
        print(f"  Action      : general_chat (no DB action)")
        print(f"  Response    : [falls back to LLM]")
    else:
        status = "OK" if result.get("success") else "FAIL"
        print(f"  Action      : {status}")
        print(f"  Response    : {result['message']}")

    if show_db_item:
        print(f"  After : {db_item_state(show_db_item).strip()}")

    print(DIVIDER)
    return result


if __name__ == "__main__":
    print(f"\n{'#'*60}")
    print("  AARYA Day 11 — Pipeline Tests")
    print(f"{'#'*60}")

    # T1: check_stock — cement not in DB yet
    run_test(
        "T1: check_stock (cement not in DB)",
        "cement है क्या?",
        show_db_item="cement",
        show_db_before=False,
    )

    # T2: create_invoice — cement not in DB, should refuse
    run_test(
        "T2: create_invoice — hallucination guard (cement not in DB)",
        "5 kg cement चाहिए",
        show_db_item="cement",
        show_db_before=False,
    )

    # T3: add_stock — adds cement, show before/after
    run_test(
        "T3: add_stock — add cement 20 bags at ₹450",
        "स्टॉक में cement 20 बैग add करो ₹450 का",
        show_db_item="cement",
        show_db_before=True,
    )

    # T4: update_price — cement already in DB now, show before/after
    run_test(
        "T4: update_price — cement rate ₹450 → ₹460",
        "cement का rate ₹460 कर दो",
        show_db_item="cement",
        show_db_before=True,
    )

    # T5: add_udhaar — existing intent, should still work
    run_test(
        "T5: add_udhaar — Ramesh ₹2000",
        "Ramesh को 2000 का उधार दे दिया",
    )

    print(f"\n{'#'*60}")
    print("  Day 11 tests complete.")
    print(f"{'#'*60}\n")
