# Data Changelog — AARYA training set repair

**Date:** 2026-08-05 · **Script:** [`prepare_data.py`](prepare_data.py) (seed 42, fully deterministic — reruns are byte-identical) · **Nothing was deleted:** original files retained in `_retired/`.

## Inputs

| File | Examples | MD5 |
|---|---|---|
| original `train.jsonl` | 6,022 | `59155476ca08af900a5b6bd5acda62ad` |
| original `val.jsonl` | 670 | `0fbf63ededa2f192b002f3c5a1ae327d` |

Provenance (verified against source files in the original project tree): the 6,692 examples were produced on Day 7 by `combine_training_data.py` as **2,136 unique synthetic shop conversations (duplicated 2× as deliberate oversampling) + 2,420 examples from the public bfsi-hinglish dataset**. The raw curation pool was **106,309 examples**: 101,476 samvaad-hi-v1 (downloaded, deliberately excluded to preserve the shop persona), 2,694 bfsi-hinglish (2,420 kept), 2,139 raw synthetic generations across 43 Gemini/Claude batch files (2,136 kept).

## Defects found in the original split

1. **Train/val contamination:** the 2× synthetic oversampling was applied *before* the random split, so 393 of 670 val examples (59%) also appeared verbatim in train. **Evaluation metrics from the original split (eval_loss 0.166, token-accuracy 95.9%) are unreliable and are retired.**
2. 1,727 duplicate lines inside train itself (same oversampling).
3. 38 conversations ended on a dangling user turn (truncated generations).

## Transformations applied (in order)

| # | Transformation | Count |
|---|---|---|
| 1 | Pooled original train + val | 6,692 |
| 2 | Dangling trailing user-turns removed (conversation kept) | 38 turns |
| 3 | Exact duplicates removed (canonical-JSON hash) | −2,136 |
| 4 | Near-duplicates removed (NFC + casefold + whitespace/punct normalization) | −0 (generation-time dedup had caught these) |
| 5 | Unique pool | 4,556 |
| 6 | Provenance split: bfsi-hinglish → `auxiliary.jsonl` (hash-matched to source; 19 unmatched examples classified by keyword fallback) | aux 2,420 / core 2,136 |
| 7 | **PII: phone numbers** — all 123 distinct 10-digit numbers deterministically mapped into the fake `90000000xx` block, consistent across the corpus | 123 distinct |
| 8 | **PII: emails** — all mapped to `@example.com` addresses | 2 distinct |
| 9 | **PII: person names (core only)** — every match against a 44-first-name + 13-surname Indian-name lexicon (Latin + Devanagari, cross-script-consistent) deterministically replaced from a disjoint synthetic name pool; profession words (Contractor, Builders…) kept for coherence | 347 tokens, 84 distinct names |
| 10 | **PII: ledger balances (core only)** — in the 77 ledger-context conversations, all amounts ≥ ₹1,000 scaled by one per-conversation factor (0.85–1.25, hash-derived) | 313 amount strings |
| 11 | Core 90/10 split, seed 42; zero overlap verified by exact **and** normalized hashes | 1,922 / 214 |

**Rationale for 9–10:** it could not be ruled out that some names/balances were seeded from real ledger entries, so ALL were treated as real and replaced (decision 2026-08-05). bfsi-hinglish is an unmodified public dataset, so only phone/email scrubbing was applied there. Names excluded from replacement: Ram/राम and Shyam/श्याम (ambiguous with greetings), Devanagari लाल (means "red"), Dhanraj/धनराज (project owner, not customer data).

**Known trade-offs:** (a) lexicon-based name detection is best-effort — uncommon names outside the 57-entry lexicon would be missed; (b) balance scaling preserves sums/differences among scaled amounts, but quantity × unit-price computations involving unscaled small prices no longer multiply exactly in some of the 77 affected conversations. If the data is later confirmed fully synthetic, re-run with `--no-amount-scaling`. (c) Amounts written as words (e.g. "एक लाख") were not scaled.

## Outputs

| File | Examples | MD5 |
|---|---|---|
| `train_clean.jsonl` (core shop domain) | 1,922 | `0f71879fa5a056bd98daa3aa437721a3` |
| `val_clean.jsonl` (core shop domain) | 214 | `e67dbb707b2cd7412a5e427457986c73` |
| `auxiliary.jsonl` (bfsi-hinglish banking subset, blended 1:1 at training time for robustness) | 2,420 | `107e7b0f96738d369505b7c6dd921232` |

Verification sweep over all three outputs: **0** non-fake phone numbers, **0** non-example.com emails, **0** train/val overlap (assert-enforced in the script).

## Pending human review

- `_review/price_sheet_examples.md` — 892 core examples contain the shop's steel price sheet (₹/kg rates). Default: **keep** (commercially mild). This file is local-only (gitignored).
- `_review/replacement_maps.json` — full original→replacement maps (audit trail; local-only, gitignored, contains pre-scrub values).

## Note on the published model

`aarya-7b` (the released adapter/GGUF) was trained on the ORIGINAL 6,692-example files, i.e. with the 2× oversampling and the contaminated split. The clean files here are the honest evaluation basis and the recommended starting point for any retraining; the model itself was not retrained as part of this cleanup.
