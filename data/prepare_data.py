"""
prepare_data.py — AARYA dataset repair (Phase 2, 2026-08-05)

Rebuilds a clean, de-identified train/val split from the original Day-7
training files. Fixes found in audit:
  1. The Day-9 "2x synthetic oversampling" was applied BEFORE the train/val
     split, so identical conversations landed in both train and val
     (393/670 val examples leaked). Here: dedup first, split last.
  2. 38 conversations ended on a dangling user turn (truncated generations).
  3. PII hygiene: emails, 10-digit phone numbers, person names and ledger
     balances in the shop (synthetic) subset are deterministically replaced.
     The bfsi-hinglish subset is an unmodified public dataset, so only
     phone/email scrubbing is applied there.
  4. bfsi-hinglish (banking/telemarketing domain) is split out to
     auxiliary.jsonl by PROVENANCE (hash-match against the source file),
     keeping the core dataset focused on shop operations.

Everything is seeded / hash-derived => byte-reproducible.
See data/CHANGELOG.md for the audit trail with counts.
"""
import argparse
import hashlib
import json
import random
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

SEED = 42
FAKE_PHONE_BASE = 9_000_000_000  # obviously-fake 90000000xx block
LARGE_AMOUNT_MIN = 1000

# --------------------------------------------------------------------------
# Name lexicons: (latin, devanagari) pairs so cross-script mentions of the
# same person map consistently. "Ram"/"राम" and "Shyam"/"श्याम" are excluded
# (too common in greetings like "राम राम"); Devanagari "लाल" excluded (color).
# "Dhanraj"/"धनराज" excluded: project owner, not customer data.
# --------------------------------------------------------------------------
FIRST_NAMES = [
    ("Ramesh", "रमेश"), ("Suresh", "सुरेश"), ("Mahesh", "महेश"),
    ("Ganesh", "गणेश"), ("Mukesh", "मुकेश"), ("Rakesh", "राकेश"),
    ("Dinesh", "दिनेश"), ("Umesh", "उमेश"), ("Harish", "हरीश"),
    ("Anil", "अनिल"), ("Sunil", "सुनील"), ("Vikas", "विकास"),
    ("Vijay", "विजय"), ("Ajay", "अजय"), ("Sanjay", "संजय"),
    ("Amit", "अमित"), ("Rohit", "रोहित"), ("Mohan", "मोहन"),
    ("Pradeep", "प्रदीप"), ("Ramji", "रामजी"), ("Ganpat", "गणपत"),
    ("Jitendra", "जितेंद्र"), ("Arvind", "अरविंद"), ("Prem", "प्रेम"),
    ("Rajesh", "राजेश"), ("Manoj", "मनोज"), ("Ashok", "अशोक"),
    ("Vinod", "विनोद"), ("Deepak", "दीपक"), ("Naresh", "नरेश"),
    ("Gopal", "गोपाल"), ("Shankar", "शंकर"), ("Ravi", "रवि"),
    ("Rohan", "रोहन"), ("Kewal", "केवल"), ("Deendayal", "दीनदयाल"),
    ("Rahul", "राहुल"), ("Nitin", "नितिन"), ("Pankaj", "पंकज"),
    ("Anjali", "अंजलि"), ("Priya", "प्रिया"), ("Pooja", "पूजा"),
    ("Sunita", "सुनीता"), ("Meera", "मीरा"), ("Kiran", "किरण"),
]
FEMALE = {"Anjali", "Priya", "Pooja", "Sunita", "Meera", "Kiran"}
SURNAMES = [
    ("Sharma", "शर्मा"), ("Verma", "वर्मा"), ("Gupta", "गुप्ता"),
    ("Patel", "पटेल"), ("Yadav", "यादव"), ("Kumar", "कुमार"),
    ("Mishra", "मिश्रा"), ("Tiwari", "तिवारी"), ("Jha", "झा"),
    ("Sagar", "सागर"), ("Agarwal", "अग्रवाल"), ("Jain", "जैन"),
    ("Lal", None),  # Devanagari लाल excluded: means "red"
]
# Replacement pools: disjoint from the detection lexicon (no chain-mapping).
POOL_MALE = [
    ("Kailash", "कैलाश"), ("Bhushan", "भूषण"), ("Sudhir", "सुधीर"),
    ("Tarun", "तरुण"), ("Yogesh", "योगेश"), ("Lalit", "ललित"),
    ("Madhav", "माधव"), ("Nikhil", "निखिल"), ("Sarvesh", "सर्वेश"),
    ("Uday", "उदय"), ("Chetan", "चेतन"), ("Ishwar", "ईश्वर"),
    ("Jatin", "जतिन"), ("Kapil", "कपिल"), ("Mangal", "मंगल"),
    ("Omkar", "ओमकार"), ("Prabhat", "प्रभात"), ("Raghav", "राघव"),
    ("Tushar", "तुषार"), ("Varun", "वरुण"), ("Bharat", "भरत"),
    ("Kamlesh", "कमलेश"), ("Lakhan", "लखन"), ("Nandan", "नंदन"),
]
POOL_FEMALE = [
    ("Kavita", "कविता"), ("Nisha", "निशा"), ("Rekha", "रेखा"),
    ("Swati", "स्वाती"), ("Vandana", "वंदना"), ("Sarita", "सरिता"),
]
POOL_SURNAME = [
    ("Chaturvedi", "चतुर्वेदी"), ("Bhardwaj", "भारद्वाज"), ("Saxena", "सक्सेना"),
    ("Chauhan", "चौहान"), ("Thakur", "ठाकुर"), ("Rathore", "राठौर"),
    ("Solanki", "सोलंकी"), ("Bhatt", "भट्ट"), ("Dubey", "दुबे"),
    ("Pandit", "पंडित"),
]

LEDGER_KW = re.compile(
    r"उधार|udhaar|बकाया|बाकी|baaki|baki\b|khata|खाता|ledger|balance|due|NOC|clear",
    re.I,
)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE_RE = re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)")
AMOUNT_RE = re.compile(r"(?:₹|Rs\.?\s?)\s?([\d][\d,]{3,})")
AMOUNT_FACTORS = [0.85, 0.9, 0.95, 1.05, 1.1, 1.15, 1.2, 1.25]


def h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def canonical(messages) -> str:
    return json.dumps(messages, ensure_ascii=False, sort_keys=True)


def normalized(messages) -> str:
    """Aggressive normalization for near-dup detection."""
    t = " ".join(m["content"] for m in messages)
    t = unicodedata.normalize("NFC", t).lower()
    t = re.sub(r"[^\w\sऀ-ॿ]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def load_jsonl(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def indian_format(n: int) -> str:
    """1,15,400-style Indian digit grouping."""
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def word_re(token: str, devanagari: bool) -> re.Pattern:
    if devanagari:
        return re.compile(r"(?<![ऀ-ॿ])" + re.escape(token) + r"(?![ऀ-ॿ])")
    return re.compile(r"\b" + re.escape(token) + r"\b")


def build_name_maps():
    """Deterministic detection-name -> replacement-name maps, per script."""
    lat_map, dev_map = {}, {}
    for lat, dev in FIRST_NAMES:
        pool = POOL_FEMALE if lat in FEMALE else POOL_MALE
        rl, rd = pool[int(h("first:" + lat), 16) % len(pool)]
        lat_map[lat] = rl
        if dev:
            dev_map[dev] = rd
    for lat, dev in SURNAMES:
        rl, rd = POOL_SURNAME[int(h("sur:" + lat), 16) % len(POOL_SURNAME)]
        lat_map[lat] = rl
        if dev:
            dev_map[dev] = rd
    return lat_map, dev_map


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default="../_retired/train.jsonl")
    ap.add_argument("--val", default="../_retired/val.jsonl")
    ap.add_argument("--bfsi", default=None, help="bfsi-hinglish source file for provenance match")
    ap.add_argument("--synthetic-dirs", nargs="*", default=[], help="raw synthetic batch dirs")
    ap.add_argument("--outdir", default=".")
    ap.add_argument("--no-amount-scaling", action="store_true",
                    help="skip ledger-balance scaling (use if data is confirmed fully synthetic)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    outdir = Path(args.outdir)
    (outdir / "_review").mkdir(parents=True, exist_ok=True)
    stats = {}

    # ---- 1. pool ----
    pool = load_jsonl(args.train) + load_jsonl(args.val)
    stats["pool_in"] = len(pool)

    # ---- 2. repair dangling user turns ----
    dangling = 0
    for r in pool:
        while r["messages"] and r["messages"][-1]["role"] == "user":
            r["messages"].pop()
            dangling += 1
    pool = [r for r in pool if len(r["messages"]) >= 2]
    stats["dangling_turns_removed"] = dangling
    stats["after_repair"] = len(pool)

    # ---- 3. exact dedup ----
    seen, unique = set(), []
    for r in pool:
        k = h(canonical(r["messages"]))
        if k not in seen:
            seen.add(k)
            unique.append(r)
    stats["exact_dups_removed"] = len(pool) - len(unique)

    # ---- 4. near-dup dedup (normalized) ----
    seen_n, pool2 = set(), []
    for r in unique:
        k = h(normalized(r["messages"]))
        if k not in seen_n:
            seen_n.add(k)
            pool2.append(r)
    stats["near_dups_removed"] = len(unique) - len(pool2)
    stats["unique_pool"] = len(pool2)

    # ---- 5. provenance: aux (bfsi) vs core (synthetic shop) ----
    bfsi_keys = set()
    if args.bfsi:
        for r in load_jsonl(args.bfsi):
            if "messages" in r:
                bfsi_keys.add(h(normalized(r["messages"])))
    synth_keys = set()
    for d in args.synthetic_dirs:
        for f in sorted(Path(d).glob("*batch_*.json")):
            try:
                data = json.load(open(f, encoding="utf-8"))
            except Exception:
                continue
            lst = data if isinstance(data, list) else next(
                (data[k] for k in ("conversations", "data", "examples", "items")
                 if isinstance(data, dict) and k in data), [])
            for item in lst:
                if isinstance(item, dict) and "messages" in item:
                    synth_keys.add(h(normalized(item["messages"])))
    core, aux, unmatched = [], [], 0
    for r in pool2:
        k = h(normalized(r["messages"]))
        if k in bfsi_keys:
            aux.append(r)
        elif k in synth_keys:
            core.append(r)
        else:
            unmatched += 1
            # fallback: banking keywords with no shop context -> aux
            t = " ".join(m["content"] for m in r["messages"])
            bank = re.search(r"loan|EMI|credit card|debit card|lounge|CIBIL|policy|premium|demat|mutual fund|fixed deposit|salary slip", t, re.I)
            shop = re.search(r"TMT|sariya|सरिया|steel|loha|लोहा|angle|एंगल|channel|चैनल|pipe|पाइप|MS |फ्लैट|GI ", t)
            (aux if (bank and not shop) else core).append(r)
    stats["aux_bfsi"] = len(aux)
    stats["core_shop"] = len(core)
    stats["provenance_unmatched"] = unmatched

    # ---- 6. PII scrub ----
    # 6a. phones (everywhere): deterministic map into fake block
    all_phones = sorted({p for r in pool2 for m in r["messages"] for p in PHONE_RE.findall(m["content"])})
    phone_map = {p: str(FAKE_PHONE_BASE + i + 1) for i, p in enumerate(all_phones)}
    # 6b. emails (everywhere)
    all_emails = sorted({e for r in pool2 for m in r["messages"] for e in EMAIL_RE.findall(m["content"])})
    email_map = {e: f"contact{i+1}@example.com" for i, e in enumerate(all_emails)}
    for r in pool2:
        for m in r["messages"]:
            m["content"] = PHONE_RE.sub(lambda x: phone_map[x.group(0)], m["content"])
            m["content"] = EMAIL_RE.sub(lambda x: email_map[x.group(0)], m["content"])
    stats["phones_replaced_distinct"] = len(phone_map)
    stats["emails_replaced_distinct"] = len(email_map)

    # 6c. names (core only; bfsi is an unmodified public dataset)
    lat_map, dev_map = build_name_maps()
    name_hits = Counter()
    lat_pats = {n: word_re(n, False) for n in lat_map}
    dev_pats = {n: word_re(n, True) for n in dev_map}
    for r in core:
        for m in r["messages"]:
            c = m["content"]
            for n, pat in lat_pats.items():
                c, k = pat.subn(lat_map[n], c)
                if k:
                    name_hits[n] += k
            for n, pat in dev_pats.items():
                c, k = pat.subn(dev_map[n], c)
                if k:
                    name_hits[n] += k
            m["content"] = c
    stats["name_tokens_replaced"] = sum(name_hits.values())
    stats["distinct_names_hit"] = len(name_hits)

    # 6d. ledger balances (core, ledger-context convs only): scale all large
    # amounts in the conversation by one deterministic factor so linear
    # relations (balance - payment = remaining) survive.
    amount_convs = amount_swaps = 0
    for r in core:
        if args.no_amount_scaling:
            break
        t = " ".join(m["content"] for m in r["messages"])
        if not LEDGER_KW.search(t):
            continue
        amts = {a for m in r["messages"] for a in AMOUNT_RE.findall(m["content"])
                if int(a.replace(",", "")) >= LARGE_AMOUNT_MIN}
        if not amts:
            continue
        factor = AMOUNT_FACTORS[int(h("amt:" + canonical(r["messages"])), 16) % len(AMOUNT_FACTORS)]
        amount_convs += 1
        for old in sorted(amts, key=len, reverse=True):
            new = indian_format(round(int(old.replace(",", "")) * factor))
            for m in r["messages"]:
                if old in m["content"]:
                    m["content"] = m["content"].replace(old, new)
                    amount_swaps += 1
    stats["ledger_convs_amount_scaled"] = amount_convs
    stats["amount_strings_replaced"] = amount_swaps

    # ---- 7. price-sheet review list ----
    price_pat = re.compile(r"₹\s?6[0-9]\s?(?:-|se|से|to)?\s?(?:[67][0-9])?\s?(?:/|per|प्रति)\s?(?:kg|किलो)|TMT.{0,40}₹|₹.{0,15}प्रति किलो", re.I)
    with open(outdir / "_review" / "price_sheet_examples.md", "w", encoding="utf-8") as f:
        f.write("# Core examples containing steel price-sheet rates\n\n"
                "Default decision: KEEP (commercially mild). Delete rows here and\n"
                "re-run to exclude specific examples.\n\n")
        n_price = 0
        for i, r in enumerate(core):
            t = " ".join(m["content"] for m in r["messages"])
            if price_pat.search(t):
                n_price += 1
                first = r["messages"][0]["content"][:90].replace("\n", " ")
                f.write(f"- core[{i}]: {first}\n")
    stats["price_sheet_examples"] = n_price

    # ---- 8. split core 90/10, zero-overlap verified ----
    rng = random.Random(SEED)
    rng.shuffle(core)
    cut = int(len(core) * 0.9)
    train, val = core[:cut], core[cut:]
    tkeys = {h(canonical(r["messages"])) for r in train} | {h(normalized(r["messages"])) for r in train}
    overlap = sum(1 for r in val if h(canonical(r["messages"])) in tkeys or h(normalized(r["messages"])) in tkeys)
    assert overlap == 0, f"SPLIT CONTAMINATION: {overlap} val examples overlap train"
    stats["train_clean"] = len(train)
    stats["val_clean"] = len(val)
    stats["split_overlap_verified"] = overlap

    # ---- 9. write outputs ----
    def dump(rows, name):
        with open(outdir / name, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps({"messages": r["messages"]}, ensure_ascii=False) + "\n")
    dump(train, "train_clean.jsonl")
    dump(val, "val_clean.jsonl")
    dump(aux, "auxiliary.jsonl")
    with open(outdir / "_review" / "replacement_maps.json", "w", encoding="utf-8") as f:
        json.dump({"phones": phone_map, "emails": email_map,
                   "names_latin": lat_map, "names_devanagari": dev_map,
                   "name_hits": dict(name_hits)}, f, ensure_ascii=False, indent=2)

    # ---- 10. verification sweep on outputs ----
    leftover_phone = leftover_email = 0
    for fn in ("train_clean.jsonl", "val_clean.jsonl", "auxiliary.jsonl"):
        for r in load_jsonl(outdir / fn):
            t = " ".join(m["content"] for m in r["messages"])
            leftover_phone += sum(
                1 for p in PHONE_RE.findall(t)
                if not FAKE_PHONE_BASE < int(p) <= FAKE_PHONE_BASE + len(phone_map)
            )
            leftover_email += sum(1 for e in EMAIL_RE.findall(t) if not e.endswith("@example.com"))
    stats["VERIFY_nonfake_phones_left"] = leftover_phone
    stats["VERIFY_real_emails_left"] = leftover_email

    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
