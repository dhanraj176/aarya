# AARYA — Hinglish voice AI for Indian SMB shop operations

AARYA is an offline-first voice assistant that lets an Indian shopkeeper run
day-to-day shop operations by speaking Hindi/Hinglish: create bills, record
udhaar (credit) in the khata/ledger, check customer balances, and query or
update stock. It was built in a ~30-day sprint and piloted at a real
steel-fabrication SMB (name withheld), running fully offline on shop hardware.

The model, `aarya-7b`, is a LoRA fine-tune of Qwen2.5-7B-Instruct served
locally via Ollama: **https://huggingface.co/dhanraj176/aarya-7b**

## Architecture

```mermaid
flowchart LR
    MIC[🎤 Mic] --> VAD[RMS VAD<br/>src/vad.py]
    VAD --> STT[faster-whisper small, int8<br/>+ Silero VAD filter<br/>src/stt.py]
    STT --> CLEAN[name corrector +<br/>Hindi number words → digits]
    CLEAN --> INTENT{intent parse<br/>src/intents.py}
    INTENT -- "regex fast-path<br/>(~half of queries, skips LLM)" --> ACT
    INTENT -- LLM parse --> LLM[aarya-7b via Ollama<br/>src/llm.py]
    LLM --> ACT[action handler<br/>src/actions.py]
    ACT -- 9 intents --> DB[(SQLite ledger<br/>src/db.py)]
    ACT -- general chat --> LLM2[aarya-7b streamed reply]
    DB --> TTS[Kokoro Hindi TTS<br/>sentence-streamed<br/>src/tts.py]
    LLM2 --> TTS
    TTS --> SPK[🔊 Speaker]
```

Intents: `create_invoice`, `add_udhaar`, `check_balance`, `add_stock`,
`check_stock`, `update_price`, `add_item`, `delete_item`, `general_chat`.
LLM replies stream sentence-by-sentence into TTS so the first audio plays
while the model is still generating.

**The persona:** AARYA is a polite female shop assistant (Devanagari replies,
"जी" honorifics) who quotes rates and takes orders but *defers pricing
exceptions to the मालिक* (owner) — e.g. "बड़े ऑर्डर पर छूट के लिए मालिक से पूछ
सकती हूं जी". This behavior comes from the training data, and reflects how a
real shop actually runs.

## Training (verified — every number sourced from artifacts in this repo)

| Fact | Value | Evidence |
|---|---|---|
| Base model | Qwen/Qwen2.5-7B-Instruct | adapter_config.json (on HF) |
| Method | LoRA r=16, α=32, dropout 0.05, 7 target modules (all attn + MLP projections) | adapter_config.json |
| Run | 3 epochs, 2,259/2,259 steps, effective batch 8 | [`training/trainer_state.json`](training/trainer_state.json) |
| Train loss | 1.99 → 0.085 | trainer_state.json |
| Tokens | ~10.6M/epoch | trainer_state.json |

## Dataset

The training pool was curated from **106,309 raw examples**: 101,476
samvaad-hi-v1 (downloaded, then *deliberately excluded* — it diluted the shop
persona), 2,694 bfsi-hinglish (public), and 2,139 synthetic shop conversations
generated with Gemini 2.5 Flash and Claude across 43 batches spanning 7
regional dialects and ~15 customer personas/scenarios
([`data/generation/`](data/generation/)). Final training set: 6,692 examples.

The cleaned, de-identified release in [`data/`](data/) is:

| File | Examples | Content |
|---|---|---|
| `train_clean.jsonl` | 1,922 | core shop operations (97% code-mixed Hinglish, Devanagari + romanized) |
| `val_clean.jsonl` | 214 | same domain, zero train overlap (hash-verified) |
| `auxiliary.jsonl` | 2,420 | public bfsi-hinglish banking subset, blended at training time for robustness |

Every transformation from the original files is documented with counts in
[`data/CHANGELOG.md`](data/CHANGELOG.md).

## Evaluation integrity (read this)

During post-hoc audit I found that the original data pipeline oversampled
synthetic examples 2× *before* the train/val split, so **59% of the original
validation set also appeared in training**. The trainer-logged eval numbers
(loss 0.166, token accuracy 95.9%) are therefore retired and not claimed
anywhere. A clean re-evaluation protocol on the rebuilt split lives in
[`eval/`](eval/) — results pending the GPU run (`eval/evaluate_colab.ipynb`).
I'd rather report no number than a contaminated one.

## Run it yourself

```bash
pip install -r requirements.txt

# 1. model: download aarya-7b-q4.gguf from HF into models/, then
ollama create aarya-7b -f models/Modelfile

# 2. synthetic demo database (no real data anywhere in this repo)
python demo/seed_demo_db.py

# 3. talk to it (needs a microphone)
python src/pipeline.py
```

Configuration (shop name, DB path, mic thresholds, model name) is via
`AARYA_*` environment variables — see [`src/config.py`](src/config.py).
Text-only regression tests that need no mic/Ollama: `python tests/test_day12.py`.

## Honest gaps

- **Eval numbers are pending** — see above. Nothing is claimed until the clean run exists.
- **The Colab training notebooks were not recovered** into this repo; training
  facts are backed by the surviving `trainer_state.json` + adapter config
  rather than the notebook itself ([`training/README.md`](training/README.md)).
- The published model was trained on the *original* (oversampled,
  contaminated-split) data, not the cleaned files — retraining on
  `data/train_clean.jsonl` is the recommended next step.
- The intent layer has known misses: possessive balance queries like
  "रमेश का बकाया कितना है" lose the customer name in the regex fallback path,
  and multi-action utterances ("bill banao aur udhaar likh do") are not split.
- No measured WER for Hindi STT or end-to-end latency figures are published —
  the pipeline prints per-stage timings, but pilot logs weren't retained in
  citable form.
- Piloted at exactly one shop, in one trade (steel). No claim of generality.

## What I'd do differently

1. **Split before oversampling.** The entire eval-contamination mess was one
   line of ordering in the data pipeline.
2. Version datasets with content hashes from day 1 (the cleanup required
   reverse-engineering provenance by hash-matching source files).
3. Scripts over notebooks for anything that produces an artifact.
4. Reserve a held-out test set *before* looking at any data.
5. Measure and log WER/latency systematically during the pilot instead of
   watching terminal timings scroll by.
