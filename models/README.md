# Models

Nothing over 100 MB lives in this repo. The model artifacts are on HuggingFace:
**https://huggingface.co/dhanraj176/aarya-7b**

| Artifact | Size | What it is |
|---|---|---|
| `aarya-7b-q4.gguf` | 4.68 GB | Q4-quantized fine-tuned Qwen2.5-7B-Instruct — what the pilot ran via Ollama |
| `adapter/` (LoRA) | ~81 MB | The un-quantized fine-tune: adapter + tokenizer, for use with transformers+PEFT |
| `trainer_state.json` | 38 KB | Full training log — the receipt for every training claim in the README |

See [`MODELCARD.md`](MODELCARD.md) for the full model card.

## Run with Ollama (how the pilot deployed it, fully offline)

```bash
# download the GGUF from HuggingFace into this directory, then:
ollama create aarya-7b -f Modelfile
ollama run aarya-7b "नमस्ते, 5 किलो TMT का rate बताओ"
```

The [`Modelfile`](Modelfile) carries the persona system prompt and the ChatML
template matching the fine-tune.

## Run with transformers + PEFT

```python
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

base = AutoModelForCausalLM.from_pretrained("Qwen/Qwen2.5-7B-Instruct", device_map="auto")
model = PeftModel.from_pretrained(base, "dhanraj176/aarya-7b")
tok = AutoTokenizer.from_pretrained("dhanraj176/aarya-7b")
```
