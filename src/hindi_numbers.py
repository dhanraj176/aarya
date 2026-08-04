import sys
sys.stdout.reconfigure(encoding='utf-8')

import re

HINDI_NUMBERS = {
    # Units
    "एक": "1", "एका": "1",
    "दो": "2", "दू": "2", "दुई": "2",
    "तीन": "3", "तिन": "3", "तीनी": "3",
    "चार": "4", "चारी": "4",
    "पांच": "5", "पाँच": "5", "पंच": "5",
    "छह": "6", "छः": "6", "छे": "6",
    "सात": "7",
    "आठ": "8",
    "नौ": "9", "नो": "9",

    # Tens
    "दस": "10", "दश": "10",
    "ग्यारह": "11", "बारह": "12", "तेरह": "13", "चौदह": "14",
    "पंद्रह": "15", "सोलह": "16", "सत्रह": "17", "अठारह": "18", "उन्नीस": "19",
    "बीस": "20",
    "तीस": "30",
    "चालीस": "40",
    "पचास": "50",
    "साठ": "60",
    "सत्तर": "70",
    "अस्सी": "80",
    "नब्बे": "90",

    # Hundreds — multi-word phrases must come before single words
    "एक सौ": "100",
    "दो सौ": "200", "दूसौ": "200",
    "तीन सौ": "300", "तीनसौ": "300",
    "चार सौ": "400", "चारसौ": "400",
    "पांच सौ": "500", "पाँच सौ": "500",
    "पांसो": "500", "पाँसो": "500",
    "पाँचसौ": "500", "पांचसौ": "500",
    "छह सौ": "600", "छःसौ": "600",
    "सात सौ": "700", "सातसौ": "700",
    "आठ सौ": "800", "आठसौ": "800",
    "नौ सौ": "900", "नौसौ": "900",
    "सौ": "100",

    # Thousands — multi-word first
    "दो हज़ार": "2000", "दो हजार": "2000",
    "तीन हज़ार": "3000", "तीन हजार": "3000",
    "चार हज़ार": "4000", "चार हजार": "4000",
    "पांच हज़ार": "5000", "पाँच हज़ार": "5000", "पांच हजार": "5000",
    "दस हज़ार": "10000", "दस हजार": "10000",
    "हज़ार": "1000", "हजार": "1000",

    # Lakhs
    "एक लाख": "100000",
    "दो लाख": "200000",
    "पांच लाख": "500000", "पाँच लाख": "500000",
    "दस लाख": "1000000",
    "लाख": "100000",
}

# Sort longest phrase first so multi-word entries match before their parts
SORTED_NUMBERS = sorted(HINDI_NUMBERS.items(), key=lambda x: -len(x[0]))

# Verb stems after which "दो" is an imperative (give/do), not the number two
_DO_VERB_STEMS_RE = re.compile(
    r'(डाल|दे|रख|कर|ले|ला|उठा|बता|सुना|समझा|भेज|भर|खोल|बंद|बना|चला|मुझे|हमें)'
    r'(\s+)दो(?=\s|[।,.?!\n]|$)'
)
# "दो" at end of utterance is also imperative ("give it")
_END_DO_RE = re.compile(r'\bदो(?=\s*(?:[।,.?!\n]|$))')
_DO_PLACEHOLDER = '\x00DO\x00'


def convert_hindi_numbers(text):
    """Replace Hindi number words with digits, protecting verb-use of 'दो'."""
    if not text:
        return text

    # Protect "VERB दो" (imperative) and end-of-utterance "दो" with a placeholder
    result = _DO_VERB_STEMS_RE.sub(r'\1\2' + _DO_PLACEHOLDER, text)
    result = _END_DO_RE.sub(_DO_PLACEHOLDER, result)

    # Apply all number substitutions (longest phrase first)
    for word, num in SORTED_NUMBERS:
        result = re.sub(re.escape(word), num, result)

    # Restore protected "दो" instances
    result = result.replace(_DO_PLACEHOLDER, 'दो')
    return result


if __name__ == "__main__":
    tests = [
        # Verb protection — should NOT convert दो
        ("डाल दो",                       "डाल दो"),
        ("दे दो",                         "दे दो"),
        ("रख दो",                         "रख दो"),
        ("मुझे दो",                       "मुझे दो"),
        ("पांच किलो दो",                 "5 किलो दो"),  # end-of-utterance
        # Number conversion — SHOULD convert दो
        ("दो बैग",                        "2 बैग"),
        ("दो किलो",                       "2 किलो"),
        ("अच्छा आरिया दो बेग सेमेंट डाल दो", "अच्छा आरिया 2 बेग सेमेंट डाल दो"),
        # Other numbers — should still work
        ("पांसो रुपये का उधार",           "500 रुपये का उधार"),
        ("दू इंच का पाइप दस किलो",       "2 इंच का पाइप 10 किलो"),
        ("सुरेश का पाँच सौ का उधार",     "सुरेश का 500 का उधार"),
        ("रमेश को दो हज़ार का बिल",      "रमेश को 2000 का बिल"),
        ("दस लाख का सामान",              "1000000 का सामान"),
    ]
    print("HINDI NUMBER CONVERTER TEST:")
    print("=" * 50)
    all_ok = True
    for text, expected in tests:
        got = convert_hindi_numbers(text)
        status = "✅" if got == expected else "⚠️ "
        if got != expected:
            all_ok = False
        print(f"{status} Before: {text}")
        print(f"   After : {got}")
        if got != expected:
            print(f"   Expect: {expected}")
        print()
    print("✅ All passed" if all_ok else "⚠️  Some mismatches — check above")
