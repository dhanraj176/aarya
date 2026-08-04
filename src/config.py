"""Central configuration for the AARYA pipeline.

Every value can be overridden with an environment variable so the same code
runs against any shop/database without edits. Defaults are demo-safe: no real
business name, DB and logs live inside the repo (both gitignored).
"""
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Identity — the deployed pilot used the real shop's name here.
SHOP_NAME = os.getenv("AARYA_SHOP_NAME", "Demo Steel Traders")

# LLM (served by Ollama; see models/README.md for setup)
OLLAMA_BASE = os.getenv("AARYA_OLLAMA_URL", "http://localhost:11434")
OLLAMA_CHAT_URL = f"{OLLAMA_BASE}/api/chat"
MODEL_NAME = os.getenv("AARYA_MODEL", "aarya-7b")

# STT — "small" saves ~3s per turn vs "medium" with acceptable Hindi accuracy
WHISPER_MODEL = os.getenv("AARYA_WHISPER_MODEL", "small")

# TTS
KOKORO_VOICE = os.getenv("AARYA_KOKORO_VOICE", "hf_beta")  # Hindi Female 2

# Audio / VAD
SAMPLE_RATE = 16000
MAX_RECORD_SECONDS = 30
SILENCE_THRESHOLD = int(os.getenv("AARYA_SILENCE_THRESHOLD", "500"))  # RMS; raise for noisy mics
SILENCE_DURATION = float(os.getenv("AARYA_SILENCE_DURATION", "1.2"))  # seconds of quiet to stop

# Storage
DB_PATH = Path(os.getenv("AARYA_DB_PATH", REPO_ROOT / "db" / "aarya_demo.db"))
LOGS_DIR = Path(os.getenv("AARYA_LOGS_DIR", REPO_ROOT / "logs"))

SYSTEM_PROMPT = f"""तुम AARYA हो — {SHOP_NAME} स्टील दुकान की AI सहायक।

CRITICAL नियम:
1. अगर customer का message अजीब/अस्पष्ट है → हमेशा पूछो: "माफ़ कीजिए जी, फिर से बोलिए?"
2. कभी guess मत करो — अगर समझ न आए तो साफ़ पूछो
3. कभी item invent मत करो (जैसे प्याज, सब्ज़ी — हम steel shop हैं!)
4. केवल ये items हैं: pipe, angle, flat, round, square, sheet, screw, welding rod

जब आइटम स्पष्ट हो:
- जवाब हिंदी (देवनागरी) में 1-2 छोटे वाक्य
- Format: "ठीक है जी, [item] [size] [quantity] लिख लिया"
- ग्राहक को "जी" कहो

अगर unclear हो: "माफ़ कीजिए जी, फिर से बोलिए?" """
