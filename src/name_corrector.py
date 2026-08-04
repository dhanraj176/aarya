import sys
sys.stdout.reconfigure(encoding='utf-8')

import re

# Maps correct name → list of Whisper mishearing variants.
# Variants are tried longest-first so "रामेश" matches before "मेश".
COMMON_NAMES = {
    "रमेश":   ["रामेश", "रमेश्", "रमश", "रमेस", "मेश"],
    "सुरेश":  ["शुरेश", "सुरेश्", "सुरश", "सुरेस", "सुरस", "शुरश"],
    "महेश":   ["मेहेश", "महेश्", "महेस"],
    "गणेश":   ["गनेश", "गणेस", "गनश"],
    "मुकेश":  ["मुकेस", "मूकेश"],
    "राकेश":  ["राकेस", "रकेश"],
    "दिनेश":  ["दिनेस", "दीनेश"],
    "उमेश":   ["ऊमेश", "उमेस"],
    "हरीश":   ["हरिस", "हरीस"],
    "अनिल":   ["अनिल्", "आनिल"],
    "सुनील":  ["सुनिल", "सुनील्"],
    "विकास":  ["विकस", "विकाश"],
    "विजय":   ["विजै", "विजय्"],
    "अजय":    ["अजै", "आजय"],
    "संजय":   ["सञ्जय", "सन्जय"],
    "अमित":   ["अमीत", "अमित्"],
    "रोहित":  ["रोहीत", "रोहित्"],
    "मोहन":   ["मोहन्", "मोहान"],
    "धनराज":  ["धन्राज", "धनराज्", "तनराज्", "तनराज"],
    "राम":    ["राम्", "रम"],
    "श्याम":  ["श्यम", "शाम"],
}

# Pre-compute: (pattern, correct_name) sorted longest variant first so
# "रामेश" is tried before "मेश", preventing partial re-matches.
_REPLACEMENTS = sorted(
    [(re.compile(r'(?<![^\s])' + re.escape(v) + r'(?![^\s])'), correct)
     for correct, variants in COMMON_NAMES.items()
     for v in variants],
    key=lambda x: -len(x[0].pattern)
)


def correct_names(text):
    """Replace Whisper mishearings of Indian names.

    Uses word-boundary guards so 'मेश' inside 'रमेश' is never re-matched
    after 'रमेस' → 'रमेश' has already run.
    """
    if not text:
        return text
    result = text
    for pattern, correct in _REPLACEMENTS:
        result = pattern.sub(correct, result)
    return result


if __name__ == "__main__":
    tests = [
        ("मेश के लिए बिल",        "रमेश के लिए बिल"),
        ("शुरेश का उधार",         "सुरेश का उधार"),
        ("तनराज जी कैसे हो",      "धनराज जी कैसे हो"),
        ("महेस का बकाया",         "महेश का बकाया"),
        ("सुरेस के लिए पाइप",     "सुरेश के लिए पाइप"),
        ("रमेस को पांच सौ दो",    "रमेश को पांच सौ दो"),
        ("रामेश के लिए बिल",      "रमेश के लिए बिल"),
    ]
    print("NAME CORRECTOR TEST:")
    print("=" * 50)
    all_ok = True
    for text, expected in tests:
        got = correct_names(text)
        status = "✅" if got == expected else "⚠️ "
        if got != expected:
            all_ok = False
        print(f"{status} Before: {text}")
        print(f"   After : {got}")
        if got != expected:
            print(f"   Expect: {expected}")
        print()
    print("✅ All passed" if all_ok else "⚠️  Some mismatches — check above")
