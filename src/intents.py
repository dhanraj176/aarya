import sys
sys.stdout.reconfigure(encoding='utf-8')

import json
import re
import requests

from config import OLLAMA_CHAT_URL as OLLAMA_URL, MODEL_NAME

INTENT_PROMPT = """You are AARYA's intent parser for an Indian steel/hardware shop.
Given a Hindi, English, or Hinglish voice transcript, extract structured intent data.

IMPORTANT: Voice transcripts may start with filler words — ignore them and focus on the core request.
Filler words to ignore: अच्छा, आ रही है, अरे, बस, ज़रा, यार, हाँ, ठीक है, आरिया, AARYA
Spelling variations in voice: सिमेंट/सेमेंट=cement, बेग=bag, रुपीस=Rs, टेफलन टेब=teflon tape

Possible intents:
- "create_invoice" — user wants to buy items / create a bill
- "add_udhaar" — user wants to record credit/udhaar
- "check_balance" — user asks a customer's outstanding balance
- "add_stock" — user wants to add received stock for an item
- "check_stock" — user asks how much stock is available
- "update_price" — user wants to change an item's selling rate
- "add_item" — user wants to add a new item to the catalog
- "delete_item" — user wants to remove an item from the catalog
- "general_chat" — anything else

Output formats (STRICTLY valid JSON, no explanation):

create_invoice: {"intent":"create_invoice","customer_name":"...","items":[{"item_name":"...","quantity":0,"unit":"kg/piece/foot"}],"bill_type":"kachha"}
add_udhaar: {"intent":"add_udhaar","customer_name":"...","amount":0}
check_balance: {"intent":"check_balance","customer_name":"..."}
add_stock: {"intent":"add_stock","item_name":"...","quantity":0,"unit":"kg/piece/bag/foot","rate":0}
check_stock: {"intent":"check_stock","item_name":"..."}
update_price: {"intent":"update_price","item_name":"...","new_price":0}
add_item: {"intent":"add_item","item_name":"...","unit":"kg/piece/bag/foot","selling_rate":0,"initial_stock":0}
delete_item: {"intent":"delete_item","item_name":"..."}
general_chat: {"intent":"general_chat"}

INTENT DISAMBIGUATION:
- QUANTITY + ITEM + want/buy/give → create_invoice: "5 kg cement चाहिए", "2 bag cement दे दो"
- ASKING about availability/stock → check_stock: "cement है क्या?", "TMT stock में है?"
- KEY RULE: specific quantity ("5 kg", "2 bag") = BUYING = create_invoice
- Question words (है क्या, available, कितना) WITHOUT quantity = check_stock
- "स्टॉक में डाल" WITH quantity = add_stock (adding to inventory, not selling)
- CRITICAL: "X डाल दो" WITHOUT "स्टॉक में" = customer BUYING = create_invoice (NOT add_stock)

Examples:

Input: "रमेश के लिए 2 इंच पाइप 5 किलो का बिल बनाओ"
Output: {"intent":"create_invoice","customer_name":"रमेश","items":[{"item_name":"2 इंच पाइप","quantity":5,"unit":"kg"}],"bill_type":"kachha"}

Input: "सुरेश के खाते में 500 रुपये उधार लिख दो"
Output: {"intent":"add_udhaar","customer_name":"सुरेश","amount":500}

Input: "रमेश का बकाया कितना है"
Output: {"intent":"check_balance","customer_name":"रमेश"}

Input: "नमस्ते AARYA"
Output: {"intent":"general_chat"}

Input: "स्टॉक में cement 20 बैग add करो ₹450 का"
Output: {"intent":"add_stock","item_name":"cement","quantity":20,"unit":"bag","rate":450}

Input: "cement है क्या?"
Output: {"intent":"check_stock","item_name":"cement"}

Input: "TMT stock में है?"
Output: {"intent":"check_stock","item_name":"TMT"}

Input: "MS pipe stock में है?"
Output: {"intent":"check_stock","item_name":"MS pipe"}

Input: "5 kg cement चाहिए"
Output: {"intent":"create_invoice","customer_name":null,"items":[{"item_name":"cement","quantity":5,"unit":"kg"}],"bill_type":"kachha"}

Input: "2 bag Ultratech cement दे दो"
Output: {"intent":"create_invoice","customer_name":null,"items":[{"item_name":"Ultratech cement","quantity":2,"unit":"bag"}],"bill_type":"kachha"}

Input: "TMT 10mm 100 kg चाहिए"
Output: {"intent":"create_invoice","customer_name":null,"items":[{"item_name":"TMT 10mm","quantity":100,"unit":"kg"}],"bill_type":"kachha"}

Input: "TMT का rate ₹78 कर दो"
Output: {"intent":"update_price","item_name":"TMT","new_price":78}

Input: "wire को catalog से हटा दो"
Output: {"intent":"delete_item","item_name":"wire"}

Input: "आ रही है, सिमेंट है क्या?"
Output: {"intent":"check_stock","item_name":"cement"}

Input: "अच्छा आरिया 2 बेग अल्ट्रा टेक सेमेंट डाल दो"
Output: {"intent":"create_invoice","customer_name":null,"items":[{"item_name":"Ultratech cement","quantity":2,"unit":"bag"}],"bill_type":"kachha"}

Input: "रमेश की कितनी उधारी बाकी है"
Output: {"intent":"check_balance","customer_name":"रमेश"}

Input: "500 ग्राम टेफलन टेब डाल दो स्टॉक में 12 रुपीस का"
Output: {"intent":"add_stock","item_name":"teflon tape","quantity":500,"unit":"gram","rate":12}

Input: "अरे भाई TMT 12mm का कितना स्टॉक है"
Output: {"intent":"check_stock","item_name":"TMT 12mm"}

Input: "बस सुरेश को 1500 उधार लिख दो"
Output: {"intent":"add_udhaar","customer_name":"सुरेश","amount":1500}

Input: "ज़रा रमेश का बकाया बताओ"
Output: {"intent":"check_balance","customer_name":"रमेश"}

Input: "100 किलो TMT 8mm चाहिए pakka bill के साथ"
Output: {"intent":"create_invoice","customer_name":null,"items":[{"item_name":"TMT 8mm","quantity":100,"unit":"kg"}],"bill_type":"pakka"}

Input: "अच्छा आरिया 2 बेग अल्ट्रा टेक सेमेंट डाल दो"
Output: {"intent":"create_invoice","customer_name":null,"items":[{"item_name":"Ultratech cement","quantity":2,"unit":"bag"}],"bill_type":"kachha"}

Now extract from:
INPUT: """


# ──── Rule-based fallback heuristic ─────────────────────────────────────────
# Used when LLM returns general_chat but transcript has clear intent signals.

_ITEM_CANONICAL = [
    ("cement",       ["cement", "सीमेंट", "सिमेंट", "सेमेंट"]),
    ("Ultratech",    ["ultratech", "अल्ट्राटेक", "ultra tech", "अल्ट्रा टेक"]),
    ("ACC",          ["acc", "ए.सी.सी"]),
    ("TMT",          ["tmt", "सरिया", "टीएमटी", "टी.एम.टी"]),
    ("pipe",         ["pipe", "पाइप", "पाईप"]),
    ("teflon tape",  ["teflon", "टेफलन", "टेफलॉन", "टेब", "टेप"]),
    ("wire",         ["wire", "तार", "gi wire"]),
    ("angle",        ["angle", "एंगल"]),
    ("welding rod",  ["welding", "वेल्डिंग", "rod"]),
    ("putty",        ["putty", "पुट्टी"]),
    ("PVC pipe",     ["pvc", "पीवीसी"]),
    ("MS flat",      ["flat", "फ्लैट"]),
]

_UNIT_RE = re.compile(
    r'(\d+(?:\.\d+)?)\s*'
    r'(kg|kilo|किलो|gram|ग्राम|bag|बैग|बेग|meter|metre|मीटर|piece|foot|feet|फुट|inch|इंच)',
    re.IGNORECASE,
)
_RATE_RE = re.compile(
    r'(\d+(?:\.\d+)?)\s*(?:rs|र[ुू]पए|र[ुू]पये|र[ुू]पीस|र[ुू]पया|rupees|₹)',
    re.IGNORECASE,
)

# Whisper mishearings of "stock": stop→stock, stack→stock, स्टाक, स्टोक
_STOCK_WORD_RE = re.compile(
    r'(?:stock|स्टॉक|स्टाक|स्टोक|stack|stop)',
    re.IGNORECASE,
)
# "stock में" context: stock word + preposition OR action verb
_STOCK_CONTEXT_RE = re.compile(
    r'(?:stock|स्टॉक|स्टाक|स्टोक|stack|stop)'
    r'\s*(?:में|me\b|mein|मे|करदो|कर\s*दो|update|अपडेट)',
    re.IGNORECASE,
)
# Add verb without stock keyword: डाल दो/डालो/add karo — signals inventory addition
# दाल दो included: Whisper mishears ड as द
_ADD_VERB_RE = re.compile(
    r'[डद]ाल\s*दो|[डद]ालो|add\s*kar|add\s*कर|जोड़\s*दो',
    re.IGNORECASE,
)


def _detect_item(text_lower):
    """Return canonical item name if any known item term found in text."""
    for canonical, variants in _ITEM_CANONICAL:
        for v in variants:
            if v.lower() in text_lower:
                return canonical
    return None


def _keyword_fallback(text):
    """Return best-effort intent dict from keyword patterns, or None."""
    tl = text.lower()

    # check_balance: balance/udhaar question about a named customer
    if re.search(r'कितन', tl) and re.search(r'उधार\w*|बकाय\w*|बाकी|बाकि', tl):
        name_m = re.search(r'(\w+)\s+(?:की|का|के|कि)\s+कितन', text)
        customer = name_m.group(1) if name_m else None
        result = {"intent": "check_balance", "_fallback": True}
        if customer:
            result["customer_name"] = customer
        return result

    # add_stock: stock context + explicit add verb (separate from "stock में है" = check_stock)
    # _STOCK_CONTEXT_RE alone is insufficient — "stock में है" would wrongly trigger add_stock.
    if ((_STOCK_CONTEXT_RE.search(tl) and re.search(r'[डद]ाल|add|जोड़|करदो|कर\s*दो|kar\s*do|karo', tl)) or
            (_STOCK_WORD_RE.search(tl) and re.search(r'[डद]ाल|दाल|add|जोड़|करदो|कर\s*दो|kar\s*do|karo|खाली', tl))):
        qty_m = _UNIT_RE.search(text)
        rate_m = _RATE_RE.search(text)
        item = _detect_item(tl)
        return {
            "intent": "add_stock",
            "item_name": item or "",
            "quantity": float(qty_m.group(1)) if qty_m else 0,
            "unit": qty_m.group(2) if qty_m else "piece",
            "rate": float(rate_m.group(1)) if rate_m else 0,
            "_fallback": True,
        }

    # check_stock: availability question without numeric quantity
    # Note: no \b — Hindi matra chars (ा, ो) break word-boundary anchors
    if re.search(r'है\s*(?:क्या|ना)|available|उपलब्ध|(?:stock|स्टॉक)\s*(?:में\s*)?(?:है|hai)', tl):
        item = _detect_item(tl)
        if item:
            return {"intent": "check_stock", "item_name": item, "_fallback": True}

    # create_invoice: numeric quantity + unit + known item (no stock-add keyword)
    qty_m = _UNIT_RE.search(text)
    if qty_m:
        item = _detect_item(tl)
        if item:
            return {
                "intent": "create_invoice",
                "customer_name": None,
                "items": [{"item_name": item,
                           "quantity": float(qty_m.group(1)),
                           "unit": qty_m.group(2)}],
                "bill_type": "kachha",
                "_fallback": True,
            }

    # update_price: price keyword + change verb (e.g. "rate 78 कर दो" — number between them)
    if re.search(r'(?:rate|दाम|price|कीमत|दर)', tl) and \
            re.search(r'(?:कर\s*दो|change|बदल|update)', tl):
        price_m = re.search(r'(\d+(?:\.\d+)?)', text)
        item = _detect_item(tl)
        if item and price_m:
            return {"intent": "update_price", "item_name": item,
                    "new_price": float(price_m.group(1)), "_fallback": True}

    return None


# ──── Parser ──────────────────────────────────────────────────────────────────

def _regex_preclassify(user_text):
    """Fast-path: return intent dict for high-confidence patterns, else None.
    Saves 2-3s by skipping the LLM call on ~50% of queries."""
    tl = user_text.lower()

    # check_balance: "कितना बकाया/उधार" — very specific signal
    if re.search(r'कितन', tl) and re.search(r'बकाय|उधार|बाकी|बाकि', tl):
        result = _keyword_fallback(user_text)
        if result and result.get("intent") == "check_balance":
            return result

    # check_stock: availability check without a numeric purchase quantity
    if re.search(r'(?:stock|स्टॉक)\s*(?:में\s*)?(?:है|hai)|है\s*(?:क्या|ना)|available|उपलब्ध', tl):
        if not _UNIT_RE.search(user_text):
            result = _keyword_fallback(user_text)
            if result and result.get("intent") == "check_stock":
                return result

    # update_price: price keyword + change verb (number may appear between them)
    if re.search(r'(?:rate|दाम|price|कीमत|दर)', tl) and \
            re.search(r'(?:कर\s*दो|change|बदल|update)', tl):
        result = _keyword_fallback(user_text)
        if result and result.get("intent") == "update_price":
            return result

    return None


def parse_intent(user_text):
    """Send transcript to model, return structured intent dict.
    Fast path: regex pre-classifier for obvious patterns (skips LLM, saves 2-3s).
    Falls back to keyword heuristic if LLM returns general_chat."""

    # ── Fast path ──────────────────────────────────────────────────────────────
    pre = _regex_preclassify(user_text)
    if pre:
        print(f"   [PreCheck: {pre['intent']} — LLM skipped]", flush=True)
        return pre

    # ── LLM path ──────────────────────────────────────────────────────────────
    payload = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": INTENT_PROMPT + user_text}],
        "stream": False,
        "options": {"temperature": 0, "num_predict": 200},
    }
    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=30)
        raw = response.json()["message"]["content"].strip()
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            parsed = json.loads(json_match.group())
            if parsed.get("intent") == "general_chat":
                fallback = _keyword_fallback(user_text)
                if fallback:
                    print(f"   [Fallback: LLM→general_chat overridden → {fallback['intent']}]",
                          flush=True)
                    return fallback
            # Sanity: verify add_stock has a stock context signal.
            # Whisper mishears "stock" as stop/stack/स्टाक — all accepted.
            # Also allow: add verb + price + no customer = strong stock-add signal.
            # T2 (empty_stock) and T3 (multi-action) are known gaps — Day 14.
            if parsed.get("intent") == "add_stock":
                tl = user_text.lower()
                # Primary: stock word + preposition or action verb
                has_stock_kw = bool(_STOCK_CONTEXT_RE.search(tl))
                # Secondary: stock word alone + any action verb
                if not has_stock_kw:
                    has_stock_kw = bool(_STOCK_WORD_RE.search(tl)) and \
                                   bool(re.search(r'डाल|दाल|add|जोड़|करदो|कर\s*दो|kar\s*do|karo|खाली', tl))
                # Tertiary: add verb + price + no customer name → stock addition
                has_add_signal = (bool(_ADD_VERB_RE.search(tl)) and
                                  bool(_RATE_RE.search(user_text)) and
                                  not parsed.get("customer_name"))
                if not has_stock_kw and not has_add_signal:
                    qty_m = _UNIT_RE.search(user_text)
                    item = _detect_item(tl)
                    print(f"   [Sanity: add_stock without stock context → create_invoice]",
                          flush=True)
                    return {
                        "intent": "create_invoice",
                        "customer_name": None,
                        "items": [{
                            "item_name": item or parsed.get("item_name", ""),
                            "quantity": float(qty_m.group(1)) if qty_m else parsed.get("quantity", 0),
                            "unit": qty_m.group(2) if qty_m else parsed.get("unit", "piece"),
                        }],
                        "bill_type": "kachha",
                        "_corrected": True,
                    }
            return parsed
    except (requests.RequestException, json.JSONDecodeError, KeyError):
        pass
    # LLM failed entirely — try fallback before giving up
    fallback = _keyword_fallback(user_text)
    if fallback:
        print(f"   [Fallback: LLM error → {fallback['intent']}]", flush=True)
        return fallback
    return {"intent": "general_chat", "parse_error": True}


if __name__ == "__main__":
    tests = [
        "रमेश के लिए 2 इंच पाइप 5 किलो का बिल बनाओ",
        "सुरेश का 500 उधार लिख दो",
        "रमेश का बकाया कितना है",
        "नमस्ते AARYA",
        "आ रही है, सिमेंट है क्या?",
        "अच्छा आरिया 2 बेग अल्ट्रा टेक सेमेंट डाल दो",
        "रमेश की कितनी उधारी बाकी है",
        "500 ग्राम टेफलन टेब डाल दो स्टॉक में 12 रुपीस का",
    ]
    for t in tests:
        result = parse_intent(t)
        print(f"Input : {t}")
        print(f"Parsed: {result}\n")
