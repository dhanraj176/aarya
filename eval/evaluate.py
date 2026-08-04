"""
evaluate.py — honest re-evaluation of aarya-7b on the clean validation split.

Why this exists: the original Day-8/9 training run evaluated on a val split
where 59% of examples also appeared verbatim in train (see data/CHANGELOG.md).
The trainer-reported eval_loss 0.166 / token-accuracy 95.9% are therefore
retired. This script produces replacement numbers on data/val_clean.jsonl
(zero train overlap, verified).

Reports, overall and per keyword bucket (billing / ledger / inventory /
pricing / other):
  - full-sequence loss + token accuracy (comparable to the retired
    trainer_state.json metrics, which TRL computed over all tokens)
  - assistant-only loss + token accuracy (the metric that actually matters:
    only the model's own turns are scored)

Usage (GPU with >=16 GB, e.g. Colab A100/L4; use --load-4bit on T4):
  python evaluate.py --adapter ../aarya_lora_final/final --val ../data/val_clean.jsonl

CPU works but is very slow and needs ~30 GB RAM for fp32.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import torch

BUCKETS = {
    "billing":   re.compile(r"bill|बिल|invoice|GST|receipt|challan|चालान|pakka|पक्का", re.I),
    "ledger":    re.compile(r"udhaar|उधार|बकाया|बाकी|baaki|khata|खाता|ledger|balance|due|NOC", re.I),
    "inventory": re.compile(r"stock|स्टॉक|available|उपलब्ध|kitna (?:hai|bacha)|कितना (?:है|बचा)|माल", re.I),
    "pricing":   re.compile(r"rate|price|भाव|मूल्य|₹\s?\d+\s?(?:/|per|प्रति)|kitne ka|कितने का", re.I),
}


def bucket_of(text):
    hits = [b for b, pat in BUCKETS.items() if pat.search(text)]
    return hits or ["other"]


@torch.no_grad()
def score_example(model, tok, messages, device):
    """Token-level NLL + argmax accuracy, full-sequence and assistant-only."""
    ids = tok.apply_chat_template(messages, tokenize=True, return_tensors="pt").to(device)
    # assistant-token mask via prefix lengths under the same template
    mask = torch.zeros(ids.shape[1], dtype=torch.bool)
    prev = 0
    for i in range(len(messages)):
        cur = len(tok.apply_chat_template(messages[: i + 1], tokenize=True))
        if messages[i]["role"] == "assistant":
            mask[prev:cur] = True
        prev = cur
    logits = model(ids).logits[0, :-1]           # predict token t+1 from t
    targets = ids[0, 1:]
    nll = torch.nn.functional.cross_entropy(logits, targets, reduction="none")
    correct = (logits.argmax(-1) == targets)
    amask = mask[1:].to(device)
    return {
        "full_nll_sum": nll.sum().item(), "full_n": targets.numel(),
        "full_correct": correct.sum().item(),
        "asst_nll_sum": nll[amask].sum().item(), "asst_n": int(amask.sum()),
        "asst_correct": correct[amask].sum().item(),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="Qwen/Qwen2.5-7B-Instruct")
    ap.add_argument("--adapter", default="../aarya_lora_final/final")
    ap.add_argument("--val", default="../data/val_clean.jsonl")
    ap.add_argument("--load-4bit", action="store_true", help="NF4 quantized load (fits a T4); numbers then reflect 4-bit precision")
    ap.add_argument("--limit", type=int, default=0, help="evaluate only the first N examples (smoke test)")
    ap.add_argument("--out", default="results.json")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel

    device = "cuda" if torch.cuda.is_available() else "cpu"
    kwargs = {}
    if args.load_4bit:
        from transformers import BitsAndBytesConfig
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16)
    else:
        kwargs["dtype"] = torch.float16 if device == "cuda" else torch.float32
    print(f"Loading {args.base} + adapter {args.adapter} on {device} "
          f"({'4-bit' if args.load_4bit else kwargs.get('dtype')})")
    tok = AutoTokenizer.from_pretrained(args.adapter)
    model = AutoModelForCausalLM.from_pretrained(args.base, device_map=device, **kwargs)
    model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()

    rows = [json.loads(l) for l in open(args.val, encoding="utf-8") if l.strip()]
    if args.limit:
        rows = rows[: args.limit]
    agg = defaultdict(lambda: defaultdict(float))
    for i, r in enumerate(rows):
        s = score_example(model, tok, r["messages"], device)
        text = " ".join(m["content"] for m in r["messages"])
        for b in ["OVERALL"] + bucket_of(text):
            for k, v in s.items():
                agg[b][k] += v
            agg[b]["n_examples"] += 1
        if (i + 1) % 25 == 0:
            print(f"  {i+1}/{len(rows)}")

    results = {"base": args.base, "adapter": args.adapter, "val": args.val,
               "n": len(rows), "precision": "4bit-nf4" if args.load_4bit else str(kwargs.get("dtype")),
               "buckets": {}}
    print(f"\n{'bucket':<10} {'n':>5} {'full loss':>10} {'full acc':>9} {'asst loss':>10} {'asst acc':>9}")
    for b in ["OVERALL"] + list(BUCKETS) + ["other"]:
        if b not in agg:
            continue
        a = agg[b]
        row = {
            "n_examples": int(a["n_examples"]),
            "full_loss": a["full_nll_sum"] / a["full_n"],
            "full_token_acc": a["full_correct"] / a["full_n"],
            "assistant_loss": a["asst_nll_sum"] / a["asst_n"],
            "assistant_token_acc": a["asst_correct"] / a["asst_n"],
        }
        results["buckets"][b] = row
        print(f"{b:<10} {row['n_examples']:>5} {row['full_loss']:>10.4f} "
              f"{row['full_token_acc']:>9.4f} {row['assistant_loss']:>10.4f} "
              f"{row['assistant_token_acc']:>9.4f}")
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nWrote {args.out}")


if __name__ == "__main__":
    main()
