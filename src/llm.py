"""LLM client: streams chat completions from the fine-tuned aarya-7b model
served by a local Ollama instance (fully offline).
"""
import json

import requests

from config import OLLAMA_CHAT_URL, MODEL_NAME, SYSTEM_PROMPT


def stream_chat(user_text, conversation_history,
                temperature=0.7, num_predict=80, num_ctx=2048, timeout=60):
    """Yield reply tokens as they stream from Ollama."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(conversation_history)
    messages.append({"role": "user", "content": user_text})
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": True,
        "options": {"temperature": temperature, "num_predict": num_predict,
                    "num_ctx": num_ctx},
    }
    response = requests.post(OLLAMA_CHAT_URL, json=payload, stream=True,
                             timeout=timeout)
    for line in response.iter_lines():
        if not line:
            continue
        data = json.loads(line)
        if "message" in data:
            token = data["message"].get("content", "")
            if token:
                yield token
        if data.get("done"):
            break
