# Evaluation

## Why the original numbers were retired

The Day-8/9 fine-tune logged `eval_loss 0.166` and `mean_token_accuracy 0.959`
(`aarya_lora_final/checkpoint-2259/trainer_state.json`). A post-hoc audit
(2026-08-05) found that the data pipeline applied 2× synthetic oversampling
*before* the train/val split, so **393 of 670 validation examples (59%) also
appeared verbatim in the training set**. Those numbers therefore measure
memorization as much as generalization, and are not quoted anywhere in this
repo as held-out performance.

Full defect analysis and the rebuilt split: [`../data/CHANGELOG.md`](../data/CHANGELOG.md).

## Honest replacement protocol

- Data: `data/val_clean.jsonl` — 214 shop-domain conversations, **zero overlap
  with train** (verified by exact and normalized hashing, assert-enforced in
  `data/prepare_data.py`).
- Model: `Qwen/Qwen2.5-7B-Instruct` + the released LoRA adapter
  (`aarya_lora_final/final/`), i.e. exactly the published model.
- Metrics ([`evaluate.py`](evaluate.py)): token-level loss and argmax accuracy,
  reported two ways — **full-sequence** (comparable to how TRL computed the
  retired numbers) and **assistant-only** (only the model's own turns scored;
  the number that matters). Per-bucket breakdown: billing / ledger /
  inventory / pricing / other (keyword-bucketed).

## Results

**PENDING RUN.** The evaluation has not been executed yet (the development
machine cannot hold a 7B model). Run `evaluate_colab.ipynb` on Colab
(A100/L4: default fp16; T4: pass `--load-4bit`, in which case numbers reflect
4-bit precision and must be labeled as such), then paste the printed table
here and commit `results.json`.

<!-- RESULTS TABLE GOES HERE — do not write numbers that did not come from results.json -->

## Caveats

- One expected-vs-actual caveat up front: `val_clean.jsonl` was PII-scrubbed
  (names/amounts deterministically replaced — see CHANGELOG §9–10) while the
  model was trained on the unscrubbed originals. Scoring is over full
  conversations (teacher-forced), so this measures language/format competence,
  not recall of specific names, and the effect should be small — but it makes
  these numbers a slightly *conservative* estimate.
- Quantized runs (`--load-4bit`) measure the 4-bit model, which is also what
  ships in the GGUF — arguably the more deployment-relevant number.
