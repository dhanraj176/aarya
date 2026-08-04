import sys
import json
import os
import time
import re
from pathlib import Path
from dotenv import load_dotenv

# Fix Windows console Unicode encoding for Hindi (Devanagari) characters
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

from google import genai
from google.genai import errors as genai_errors

load_dotenv()  # expects GEMINI_API_KEY in a local .env (gitignored)
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

MODEL = "gemini-2.5-flash"

OUTPUT_DIR = Path(__file__).resolve().parent / "raw" / "synthetic"  # not shipped in repo
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ═══════════════════════════════════════════
# 30 DIVERSE PROMPT VARIATIONS — Hardware shop
# ═══════════════════════════════════════════
PROMPT_VARIATIONS = [
    # Regional variations (10)
    ("bihari_rural_elder", "BIHARI rural elderly customers buying TMT sariya for house construction"),
    ("up_awadhi", "UP customers (Awadhi-influenced Hindi) asking about MS pipes and angles"),
    ("delhi_ncr", "Delhi NCR customers (heavy Hinglish, English mixed) about steel prices"),
    ("mumbai_marathi", "Mumbai customers (Marathi-Hindi mix) buying angles and flats"),
    ("punjabi", "Punjabi customers (some Punjabi words mixed) about bulk steel orders"),
    ("bengali_kolkata", "Kolkata customers (Bengali-Hindi mix) asking about pipes"),
    ("south_indian", "South Indian customers speaking broken Hindi about hardware"),
    ("rajasthani", "Rajasthani customers buying for construction projects"),
    ("haryanvi", "Haryanvi customers (rough rural Hindi) about TMT bars"),
    ("mp_local", "Madhya Pradesh customers about local hardware needs"),

    # Customer type variations (10)
    ("contractor_bulk", "CONTRACTORS placing large 5+ ton bulk orders"),
    ("women_customers", "WOMEN customers asking about hardware items respectfully"),
    ("genz_english", "GEN-Z customers (very English-mixed, casual) about steel"),
    ("elderly_traditional", "ELDERLY traditional customers needing slow explanations"),
    ("first_time", "FIRST-TIME customers unfamiliar with measurements"),
    ("regular_repeat", "REGULAR repeat customers with quick orders"),
    ("wholesale_buyer", "WHOLESALE customers buying for resale"),
    ("homemaker", "HOMEMAKER customers buying for home repairs"),
    ("small_contractor", "SMALL local contractors with medium orders"),
    ("project_manager", "PROJECT MANAGERS from companies placing orders"),

    # Scenario variations (10)
    ("price_negotiation", "PRICE NEGOTIATIONS - hard bargaining customers"),
    ("weight_calculations", "WEIGHT/QUANTITY CALCULATIONS - soot to kg conversions"),
    ("gst_invoice_query", "GST INVOICE queries - tax-related questions"),
    ("kachha_pakka", "KACHHA vs PAKKA bill choices and discussions"),
    ("udhaar_credit", "UDHAAR/credit tracking and reminder conversations"),
    ("upi_payment", "UPI PAYMENT confirmations and matching"),
    ("delivery_request", "DELIVERY arrangements and transport queries"),
    ("urgent_orders", "URGENT same-day orders with pressure"),
    ("complaints_returns", "COMPLAINTS about quality and RETURNS handling"),
    ("multi_item_orders", "MULTI-ITEM complex orders (3+ items in one bill)"),
]

# ═══════════════════════════════════════════
# BASE PROMPT TEMPLATE
# ═══════════════════════════════════════════
BASE_PROMPT = """You are generating Hindi training conversations for AARYA —
a universal Hindi voice AI for Indian SMB hardware/steel shops.

CRITICAL AARYA VOICE RULES:
- AARYA speaks PREMIUM HINDI ONLY (Khari Boli, Devanagari)
- AARYA always uses "ji" suffix
- AARYA uses: Namaste, Avashya, Kshama karen, Dhanyavaad, Krpaya, Sahayta
- AARYA technical English OK: GST, UPI, MS, GI, TMT, WhatsApp
- AARYA uses generic "hamari dukaan" — NO specific shop names
- AARYA NEVER says: yaar, are, babu, bitiya, ka ho, ketna

CUSTOMERS speak however they speak (Bihari, Hinglish, regional dialects).
AARYA elevates the conversation to premium Hindi.

ITEMS available (universal hardware shop):
- MS/GI Pipes: 0.5 inch, 1 inch, 1.25 inch, 1.5 inch, 2 inch, 2.5 inch, 3 inch, 4 inch
- MS Angle: 1 inch, 1.25 inch, 1.5 inch, 2 inch, 2.5 inch
- MS Flat: 1 inch, 1.25 inch, 1.5 inch, 2 inch
- TMT Sariya: 2 soot (6mm), 3 soot (10mm), 4 soot (12mm), 5 soot (16mm), 6 soot (20mm)
- Steel Sheet: 4x8 ft, 5x10 ft
- Welding rods, binding wire, screws, bolts

PRICING (realistic):
- MS Pipe: Rs 62-68/kg
- GI Pipe: Rs 75-85/kg
- MS Angle: Rs 58-64/kg
- TMT Tata: Rs 72-78/kg
- TMT local: Rs 62-66/kg
- 18% GST (9% CGST + 9% SGST)

CONVERSIONS:
- 1 soot = 1/8 inch approx 3mm
- 8 soot = 1 inch
- 3 soot TMT = approx 7.5 kg/piece (12 feet)

OUTPUT FORMAT (STRICT JSON, no markdown wrapping):
{
  "conversations": [
    {
      "id": 1,
      "messages": [
        {"role": "user", "content": "customer speech in their dialect"},
        {"role": "assistant", "content": "AARYA response in premium Devanagari Hindi"}
      ]
    }
  ]
}

IMPORTANT: All actual dialogue content MUST be written in Hindi Devanagari script.
Each conversation: 4-8 turns (alternating user/assistant)
NO shop name mentioned (universal)
AARYA Hindi NEVER breaks character

YOUR TASK FOR THIS BATCH:
Generate 50 unique conversations focused on: """

# ═══════════════════════════════════════════
# GENERATION LOOP
# ═══════════════════════════════════════════
print("=" * 70)
print("AARYA Training Data Generator")
print("=" * 70)
print(f"Target: {len(PROMPT_VARIATIONS)} batches x 50 conversations = {len(PROMPT_VARIATIONS)*50} total")
print(f"Output: {OUTPUT_DIR}")
print("=" * 70)

total_conversations = 0
failed_batches = []

for i, (slug, variation) in enumerate(PROMPT_VARIATIONS, 1):
    output_file = OUTPUT_DIR / f"batch_{i:02d}_{slug}.json"

    # Skip if already exists (resumable)
    if output_file.exists():
        with open(output_file, 'r', encoding='utf-8') as f:
            existing = json.load(f)
        count = len(existing.get("conversations", []))
        total_conversations += count
        print(f"[{i:02d}/{len(PROMPT_VARIATIONS)}] SKIP (exists): {slug} ({count} conv)")
        continue

    print(f"\n[{i:02d}/{len(PROMPT_VARIATIONS)}] Generating: {slug}")
    print(f"           Variation: {variation[:60]}...")

    full_prompt = BASE_PROMPT + variation + """

Generate exactly 50 unique conversations now.
Output ONLY valid JSON. No markdown blocks. No explanations. Just the JSON object."""

    success = False
    for attempt in range(1, 4):  # up to 3 retries per batch
        try:
            start = time.time()
            response = client.models.generate_content(
                model=MODEL,
                contents=full_prompt,
            )
            text = response.text.strip()

            # Clean response (Gemini sometimes wraps in markdown)
            text = re.sub(r'^```json\s*', '', text)
            text = re.sub(r'^```\s*', '', text)
            text = re.sub(r'```\s*$', '', text)
            text = text.strip()

            # Parse JSON
            data = json.loads(text)

            # Validate structure
            if "conversations" not in data:
                raise ValueError("Missing 'conversations' key")

            conversations = data["conversations"]
            if not isinstance(conversations, list) or len(conversations) < 10:
                raise ValueError(f"Got only {len(conversations)} conversations")

            # Add metadata
            data["batch_metadata"] = {
                "batch_id": i,
                "slug": slug,
                "variation": variation,
                "count": len(conversations)
            }

            # Save
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            elapsed = time.time() - start
            count = len(conversations)
            total_conversations += count
            print(f"           OK: {count} conversations in {elapsed:.1f}s")
            print(f"           Saved: {output_file.name}")

            # Rate limit safety (Gemini free tier: 15 RPM = 4s between requests)
            time.sleep(6)
            success = True
            break

        except json.JSONDecodeError as e:
            print(f"           JSON parse error (attempt {attempt}): {e}")
            raw_file = output_file.with_suffix('.raw.txt')
            with open(raw_file, 'w', encoding='utf-8') as f:
                f.write(text)
            print(f"           Raw saved: {raw_file.name}")
            break  # JSON errors won't self-heal on retry

        except genai_errors.ClientError as e:
            err_str = str(e)
            # Parse retry delay from API response if available
            delay_match = re.search(r"retryDelay.*?'(\d+)s'", err_str)
            if delay_match:
                wait = int(delay_match.group(1)) + 5
            else:
                wait = 65 * attempt  # exponential fallback

            # Hard stop: limit:0 means no free-tier quota at all for this model
            if "'limit': 0" in err_str and attempt == 1:
                print(f"           FATAL: No free-tier quota for model {MODEL}. Check API key billing.")
                break

            print(f"           429 rate-limit (attempt {attempt}). Waiting {wait}s...")
            time.sleep(wait)

        except Exception as e:
            print(f"           Error (attempt {attempt}): {type(e).__name__}: {e}")
            time.sleep(15 * attempt)

    if not success:
        failed_batches.append(slug)

# ═══════════════════════════════════════════
# FINAL REPORT
# ═══════════════════════════════════════════
print("\n" + "=" * 70)
print("GENERATION COMPLETE")
print("=" * 70)
print(f"Total conversations: {total_conversations}")
print(f"Output directory: {OUTPUT_DIR}")
print(f"Successful batches: {len(PROMPT_VARIATIONS) - len(failed_batches)}/{len(PROMPT_VARIATIONS)}")

if failed_batches:
    print(f"\nFailed batches ({len(failed_batches)}):")
    for slug in failed_batches:
        print(f"   - {slug}")
    print("\nRe-run the script — it will retry failed batches automatically.")

print("=" * 70)
