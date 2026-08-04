import sys
sys.stdout.reconfigure(encoding='utf-8')

import os
import json
from pathlib import Path
from datasets import load_dataset

BASE_DIR = Path(__file__).resolve().parent / "raw" / "public_datasets"  # not shipped in repo
BASE_DIR.mkdir(parents=True, exist_ok=True)

results = {}

print("=" * 60)
print("AARYA — Downloading Training Datasets")
print("=" * 60)

# ── Dataset 1: samvaad-hi-v1 ─────────────────────────────────
print("\n[1/3] samvaad-hi-v1  (sarvamai/samvaad-hi-v1)")
print("      ~100K premium Hindi conversations  |  Apache 2.0")
try:
    samvaad = load_dataset("sarvamai/samvaad-hi-v1", split="train")
    out = BASE_DIR / "samvaad_hi" / "data.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    samvaad.to_json(str(out), force_ascii=False)
    results["samvaad_hi"] = {"rows": len(samvaad), "path": out, "cols": samvaad.column_names}
    print(f"      ✅ {len(samvaad):,} rows  |  columns: {samvaad.column_names}")
    print(f"      ✅ Saved → {out}")
except Exception as e:
    results["samvaad_hi"] = {"rows": 0, "error": str(e)}
    print(f"      ❌ {e}")

# ── Dataset 2: BFSI Hinglish ─────────────────────────────────
print("\n[2/3] colloquial-hinglish-conversations  (ankitdhiman)")
print("      ~2,500 Indian banking/finance conversations")
try:
    bfsi = load_dataset("ankitdhiman/colloquial-hinglish-conversations", split="train")
    out = BASE_DIR / "bfsi_hinglish" / "data.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    bfsi.to_json(str(out), force_ascii=False)
    results["bfsi_hinglish"] = {"rows": len(bfsi), "path": out, "cols": bfsi.column_names}
    print(f"      ✅ {len(bfsi):,} rows  |  columns: {bfsi.column_names}")
    print(f"      ✅ Saved → {out}")
except Exception as e:
    results["bfsi_hinglish"] = {"rows": 0, "error": str(e)}
    print(f"      ❌ {e}")

# ── Dataset 3: VoiceAgentBench ───────────────────────────────
print("\n[3/3] VoiceAgentBench  (krutrim-ai-labs/VoiceAgentBench)")
print("      ~5,400 voice → JSON tool calls")
try:
    vab = load_dataset("krutrim-ai-labs/VoiceAgentBench", split="train")
    out = BASE_DIR / "voice_agent_bench" / "data.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    vab.to_json(str(out), force_ascii=False)
    results["voice_agent_bench"] = {"rows": len(vab), "path": out, "cols": vab.column_names}
    print(f"      ✅ {len(vab):,} rows  |  columns: {vab.column_names}")
    print(f"      ✅ Saved → {out}")
except Exception as e:
    results["voice_agent_bench"] = {"rows": 0, "error": str(e)}
    print(f"      ❌ {e}")

# ── Summary ──────────────────────────────────────────────────
print("\n" + "=" * 60)
total_rows = sum(v.get("rows", 0) for v in results.values())
ok = sum(1 for v in results.values() if "error" not in v)
print(f"DOWNLOAD COMPLETE  |  {ok}/3 succeeded  |  {total_rows:,} total rows")
print("=" * 60)

# ── Sample inspection ────────────────────────────────────────
print("\n📊 SAMPLE INSPECTIONS:")
print("=" * 60)
for name in ["samvaad_hi", "bfsi_hinglish", "voice_agent_bench"]:
    p = BASE_DIR / name / "data.json"
    if not p.exists():
        print(f"\n--- {name} --- (file missing)")
        continue
    print(f"\n--- {name} ---")
    with open(p, encoding="utf-8") as f:
        line = f.readline().strip()
    try:
        sample = json.loads(line)
        print(json.dumps(sample, ensure_ascii=False, indent=2)[:600])
    except Exception:
        print(line[:600])

# ── Disk usage ───────────────────────────────────────────────
print("\n💾 DISK USAGE:")
total_bytes = 0
for p in BASE_DIR.rglob("*.json"):
    sz = p.stat().st_size
    total_bytes += sz
    print(f"   {p.relative_to(BASE_DIR)}  →  {sz/1024/1024:.1f} MB")
print(f"   TOTAL: {total_bytes/1024/1024:.1f} MB")
