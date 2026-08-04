"""
combine_training_data.py — AARYA Day 7
Merges synthetic batches + bfsi-hinglish into train/val JSONL for Qwen fine-tune.
DECISION: samvaad-hi-v1 skipped to preserve shop-specific personality.
"""
import json
import random
import sys
from pathlib import Path
from collections import Counter

REPO_ROOT        = Path(__file__).resolve().parent.parent.parent
SYNTHETIC_DIR      = REPO_ROOT / "training_data" / "synthetic"
SYNTHETIC_CLAUDE_DIR = REPO_ROOT / "training_data" / "synthetic_claude"
PUBLIC_DIR         = REPO_ROOT / "training_data" / "public_datasets"
FINAL_DIR     = REPO_ROOT / "training_data" / "final"
TRAIN_RATIO   = 0.9
SEED          = 42
random.seed(SEED)

def log(msg, level="INFO"):
    sym = {"INFO": "  ", "OK": "✓ ", "WARN": "⚠ ", "ERR": "✗ "}
    print(f"{sym.get(level, '  ')}{msg}", flush=True)

def validate_chatml(messages):
    if not isinstance(messages, list) or len(messages) < 2:
        return False
    for m in messages:
        if not isinstance(m, dict): return False
        if "role" not in m or "content" not in m: return False
        if m["role"] not in ("user", "assistant", "system"): return False
        if not isinstance(m["content"], str) or not m["content"].strip(): return False
    roles = {m["role"] for m in messages}
    return "user" in roles and "assistant" in roles

def coerce_to_chatml(item):
    if not isinstance(item, dict): return None
    if "messages" in item and isinstance(item["messages"], list):
        return item["messages"]
    if "instruction" in item and "output" in item:
        user = item["instruction"]
        if item.get("input"): user += "\n\n" + item["input"]
        return [{"role": "user", "content": user},
                {"role": "assistant", "content": item["output"]}]
    if "question" in item and "answer" in item:
        return [{"role": "user", "content": item["question"]},
                {"role": "assistant", "content": item["answer"]}]
    if "prompt" in item and "response" in item:
        return [{"role": "user", "content": item["prompt"]},
                {"role": "assistant", "content": item["response"]}]
    return None

def extract_conv_list(data):
    if isinstance(data, list): return data
    if isinstance(data, dict):
        for key in ("conversations", "data", "examples", "items"):
            if key in data and isinstance(data[key], list):
                return data[key]
    return []

def load_synthetic_batches():
    # Collect batch files from both synthetic dirs; synthetic_claude uses claude_batch_* prefix
    files = []
    for d, pattern in [(SYNTHETIC_DIR, "batch_*.json"), (SYNTHETIC_CLAUDE_DIR, "claude_batch_*.json")]:
        if d.exists():
            files.extend(sorted(d.glob(pattern)))
        else:
            log(f"Synthetic dir missing (skipping): {d}", "WARN")
    if not files:
        log("No synthetic batch files found", "ERR")
        return []
    conversations = []
    log(f"Found {len(files)} synthetic batch files")
    broken = []
    total_attempted = total_valid = 0
    for f in files:
        try:
            with open(f, encoding="utf-8") as fp:
                data = json.load(fp)
        except json.JSONDecodeError as e:
            log(f"  {f.name}: BROKEN JSON ({e.msg} @ line {e.lineno})", "WARN")
            broken.append(f.name); continue
        except Exception as e:
            log(f"  {f.name}: ERROR ({e})", "WARN")
            broken.append(f.name); continue
        batch = extract_conv_list(data)
        valid_in_file = 0
        for item in batch:
            total_attempted += 1
            msgs = coerce_to_chatml(item)
            if msgs and validate_chatml(msgs):
                conversations.append({"messages": msgs, "source": f"synthetic:{f.stem}"})
                valid_in_file += 1
                total_valid += 1
        log(f"  {f.name}: {valid_in_file}/{len(batch)} valid")
    log(f"Synthetic total: {total_valid}/{total_attempted} valid", "OK")
    if broken: log(f"Broken files: {broken}", "WARN")
    return conversations

def load_public(path, source_name):
    if not path.exists():
        log(f"{source_name} not found: {path}", "ERR"); return []
    log(f"Loading {source_name} ...")
    # Try JSON first; fall back to JSONL (bfsi-hinglish is one object per line)
    items = []
    try:
        with open(path, encoding="utf-8") as fp:
            data = json.load(fp)
        items = extract_conv_list(data)
        if not items:
            keys = list(data.keys()) if isinstance(data, dict) else type(data).__name__
            log(f"{source_name}: unexpected JSON structure (top-level: {keys})", "ERR")
            return []
    except json.JSONDecodeError:
        # File is JSONL — parse line by line
        log(f"  {source_name}: detected JSONL format, switching to line-by-line parse")
        try:
            with open(path, encoding="utf-8") as fp:
                for lineno, line in enumerate(fp, 1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        items.append(json.loads(line))
                    except json.JSONDecodeError as e:
                        log(f"  {source_name}: bad JSON on line {lineno}: {e}", "WARN")
        except Exception as e:
            log(f"Failed to load {source_name}: {e}", "ERR"); return []
    except Exception as e:
        log(f"Failed to load {source_name}: {e}", "ERR"); return []
    valid = []
    for item in items:
        msgs = coerce_to_chatml(item)
        if msgs and validate_chatml(msgs):
            valid.append({"messages": msgs, "source": source_name})
    log(f"{source_name}: {len(valid):,} valid (from {len(items):,} raw)", "OK")
    return valid

def deduplicate(conversations):
    seen = set(); unique = []
    for c in conversations:
        first_user = next((m["content"] for m in c["messages"] if m["role"] == "user"), "")
        key = " ".join(first_user.split()).lower()[:200]
        if key and key not in seen:
            seen.add(key); unique.append(c)
    dropped = len(conversations) - len(unique)
    if dropped: log(f"Removed {dropped:,} duplicates", "WARN")
    return unique

def avg_tokens(conversations, n_sample=300):
    if not conversations: return 0
    sample = random.sample(conversations, min(n_sample, len(conversations)))
    total_words = sum(len(m["content"].split()) for c in sample for m in c["messages"])
    return int((total_words / len(sample)) * 1.3)

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    log("=" * 60); log("AARYA Day 7 — Combine training data"); log("=" * 60)

    synthetic = load_synthetic_batches()
    bfsi = load_public(PUBLIC_DIR / "bfsi_hinglish" / "data.json", "bfsi-hinglish")

    all_conv = synthetic + bfsi
    log(""); log(f"BEFORE DEDUP: {len(all_conv):,}", "OK")
    all_conv = deduplicate(all_conv)
    log(f"AFTER DEDUP : {len(all_conv):,}", "OK")

    # Day 9 fix: oversample synthetic 2:1 AFTER dedup so copies survive
    SYNTHETIC_DUPLICATION = 2
    synth_clean = [c for c in all_conv if c["source"].startswith("synthetic")]
    bfsi_clean  = [c for c in all_conv if not c["source"].startswith("synthetic")]
    all_conv = synth_clean * SYNTHETIC_DUPLICATION + bfsi_clean
    log(f"Oversampled synthetic {SYNTHETIC_DUPLICATION}x: {len(synth_clean):,} → {len(synth_clean)*SYNTHETIC_DUPLICATION:,} (total {len(all_conv):,})", "OK")
    if not all_conv:
        log("No data loaded. Aborting.", "ERR"); sys.exit(1)

    sources = Counter()
    for c in all_conv: sources[c["source"].split(":")[0]] += 1
    log(""); log("Source breakdown:")
    for src, n in sources.most_common():
        log(f"  {src:25s}  {n:>7,}  ({100*n/len(all_conv):5.1f}%)")

    random.shuffle(all_conv)
    split_idx = int(len(all_conv) * TRAIN_RATIO)
    train, val = all_conv[:split_idx], all_conv[split_idx:]

    train_path = FINAL_DIR / "train.jsonl"
    val_path = FINAL_DIR / "val.jsonl"
    with open(train_path, "w", encoding="utf-8") as fp:
        for c in train:
            fp.write(json.dumps({"messages": c["messages"]}, ensure_ascii=False) + "\n")
    with open(val_path, "w", encoding="utf-8") as fp:
        for c in val:
            fp.write(json.dumps({"messages": c["messages"]}, ensure_ascii=False) + "\n")
    log(""); log(f"Wrote train.jsonl: {len(train):,} examples", "OK")
    log(f"Wrote val.jsonl  : {len(val):,} examples", "OK")

    avg_tok = avg_tokens(all_conv)
    metadata = {
        "created": "2026-05-18", "day": 7,
        "decision": "samvaad-hi-v1 skipped — would dilute shop personality",
        "total_examples": len(all_conv),
        "train_examples": len(train), "val_examples": len(val),
        "train_ratio": TRAIN_RATIO, "seed": SEED,
        "sources": dict(sources),
        "avg_tokens_per_conv": avg_tok,
        "estimated_train_tokens": avg_tok * len(train),
    }
    with open(FINAL_DIR / "metadata.json", "w", encoding="utf-8") as fp:
        json.dump(metadata, fp, indent=2, ensure_ascii=False)
    log("Wrote metadata.json", "OK")

    train_mb = train_path.stat().st_size / 1024 / 1024
    val_mb = val_path.stat().st_size / 1024 / 1024
    log(""); log("File sizes:")
    log(f"  train.jsonl: {train_mb:.1f} MB")
    log(f"  val.jsonl  : {val_mb:.1f} MB")
    log(f"  Avg tokens/conv: ~{avg_tok}")
    log(f"  Est. train tokens: ~{metadata['estimated_train_tokens']:,}")

    log(""); log("--- Random sample (synthetic) ---")
    synth_samples = [c for c in train if c["source"].startswith("synthetic")]
    if synth_samples:
        sample = random.choice(synth_samples)
        for m in sample["messages"][:4]:
            content = m["content"][:140].replace("\n", " ")
            ellipsis = "..." if len(m["content"]) > 140 else ""
            print(f"  [{m['role']:9s}] {content}{ellipsis}")

    log(""); log("=" * 60); log("DAY 7 COMPLETE", "OK"); log("=" * 60)
    log("Next: Day 8 — Colab Pro setup")

if __name__ == "__main__":
    main()
