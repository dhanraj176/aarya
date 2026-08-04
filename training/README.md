# Training

The fine-tune ran on Colab (Day 8–9 of the sprint); the original Colab
notebooks were not recovered into this repo — see "Honest gaps" in the root
README. What IS here is the complete, verifiable training receipt.

## Verified run facts (source: [`trainer_state.json`](trainer_state.json))

| Fact | Value |
|---|---|
| Base model | Qwen/Qwen2.5-7B-Instruct (`adapter_config.json`) |
| Method | LoRA via TRL SFTTrainer — r=16, α=32, dropout 0.05, all 7 attn+MLP projections |
| Epochs / steps | 3.0 / 2,259 of 2,259 (completed; LR schedule fully decayed) |
| Batch | 2 per device, effective 8 |
| Train loss | 1.99 → 0.085 |
| Tokens seen | ~10.6M per epoch |
| Framework | PEFT 0.19.1, TRL 1.4.0, Transformers 5.8.1 |

The trainer also logged `eval_loss 0.166` / `token_accuracy 95.9%`, but those
numbers are **retired**: the val split was contaminated (59% overlap with
train — see [`../data/CHANGELOG.md`](../data/CHANGELOG.md)). Honest replacement
numbers: [`../eval/`](../eval/).

## The TEST_RUN toggle

The training notebook had a `TEST_RUN` flag: `True` ran Qwen2.5-**1.5B** for
1 epoch (513 steps) as a cheap smoke test before committing Colab credit to
the real run; `False` ran the full 7B × 3-epoch job. Both artifacts survive
(`aarya_lora_test` and `aarya_lora_final` respectively) and their
`adapter_config.json` + `trainer_state.json` confirm which is which. Only the
7B adapter (`aarya_lora_final/final/`) was quantized and deployed.

## Training data

The published adapter was trained on the ORIGINAL 6,692-example files (with
deliberate 2× synthetic oversampling and, unknowingly, the contaminated
split). The cleaned dataset in [`../data/`](../data/) is the recommended
basis for retraining; it was produced after training, not before.
