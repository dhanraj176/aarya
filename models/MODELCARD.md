---
license: apache-2.0
base_model: Qwen/Qwen2.5-7B-Instruct
language:
  - hi
  - en
tags:
  - hinglish
  - voice-assistant
  - qwen2.5
  - lora
  - india
  - smb
pipeline_tag: text-generation
---

# aarya-7b

AARYA is a Hinglish (code-mixed Hindi–English) assistant for Indian SMB shop
operations — billing, udhaar/khata (credit ledger), stock queries — fine-tuned
from **Qwen/Qwen2.5-7B-Instruct** and deployed fully offline via Ollama at a
steel-fabrication SMB pilot. It answers in Devanagari with a polite
shop-assistant persona that defers pricing exceptions to the shop owner.

Pipeline source, dataset, and audit trail: https://github.com/dhanraj176/aarya

## Files

- `aarya-7b-q4.gguf` — Q4 quantization, what the pilot ran (Ollama)
- `adapter/` — LoRA adapter + tokenizer (PEFT format, un-quantized)
- `trainer_state.json` — complete training log (the receipt for the claims below)

## Training

| | |
|---|---|
| Base | Qwen/Qwen2.5-7B-Instruct |
| Method | SFT (TRL), LoRA r=16, α=32, dropout 0.05, target: q/k/v/o/up/down/gate projections |
| Schedule | 3 epochs, 2,259 steps, effective batch 8, peak LR 7.6e-5 (fully decayed) |
| Loss | train 1.99 → 0.085 |
| Data | 6,692 conversations: 4,272 synthetic shop dialogues (Gemini/Claude-generated across 7 regional dialects, incl. deliberate 2× oversampling) + 2,420 from public bfsi-hinglish. Curated from a 106K-example raw pool (101K samvaad-hi-v1 deliberately excluded to preserve persona). |
| Stack | PEFT 0.19.1, TRL 1.4.0, Transformers 5.8.1 |

Training data was synthetic + public; a post-release audit could not fully
rule out that some names/amounts in the synthetic set were inspired by real
ledger entries, so the published dataset was conservatively de-identified
(all person names and ledger balances deterministically replaced — see
`data/CHANGELOG.md` in the repo).

## Evaluation — important disclosure

The training-time eval split was contaminated: 2× oversampling was applied
before the train/val split, so 59% of val examples also appeared in train.
**The trainer-logged eval_loss 0.166 / token-accuracy 95.9% are retired and
should not be cited.** A clean evaluation protocol on a rebuilt zero-overlap
split exists in the repo (`eval/`); results are pending and will be added
here when run. No performance numbers are claimed until then.

## Usage

Ollama (recommended — matches the pilot deployment):
```bash
ollama create aarya-7b -f Modelfile   # Modelfile in the repo, carries the persona system prompt
ollama run aarya-7b "5 किलो TMT का rate बताओ"
```

Transformers + PEFT:
```python
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

base = AutoModelForCausalLM.from_pretrained("Qwen/Qwen2.5-7B-Instruct", device_map="auto")
model = PeftModel.from_pretrained(base, "dhanraj176/aarya-7b")
tok = AutoTokenizer.from_pretrained("dhanraj176/aarya-7b")

msgs = [{"role": "user", "content": "सुरेश का 500 उधार लिख दो"}]
ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt").to(model.device)
print(tok.decode(model.generate(ids, max_new_tokens=80)[0][ids.shape[1]:], skip_special_tokens=True))
```

## Intended use & limitations

- Intended: Hinglish shop-assistant dialogue (quotes, billing talk, ledger
  queries) as the conversational layer of a voice pipeline where facts
  (prices, balances, stock) come from a database, not the model.
- The model itself does not know real prices or balances — it was trained to
  *ask* and *defer*, and the deployed system grounds values in SQLite.
- Trained on one trade (steel/hardware) + banking-domain padding; single-shop
  pilot; no generality claim.
- Language: ~97% of core training conversations are code-mixed
  Devanagari + romanized Hindi/English. Pure-English or pure-Hindi
  performance is not evaluated.
- Safety: no alignment tuning beyond the base model's; standard Qwen2.5
  limitations apply.
