"""Local keyword understanding: used for language detection on the fast ack path,
and as the fallback when the language model is unavailable (outage, no credit, timeout).
"""
from __future__ import annotations

import re

from .schemas import TicketUnderstanding

HINGLISH_MARKERS = {"mera", "meri", "mere", "nahi", "nahin", "hai", "hain", "kab", "kahan", "kya", "bhai", "bhaiya",
                    "aaya", "aayega", "mila", "kharab", "gaya", "gayi", "paisa", "paise", "wapas", "abhi", "tak", "ho",
                    "sade", "sada", "hua", "hue", "baar", "kar", "diya", "galat", "tha", "thi", "bahut", "kitna"}


def detect_language(text: str) -> str:
    if re.search(r"[ಀ-೿]", text):
        return "kn"
    if re.search(r"[ఀ-౿]", text):
        return "te"
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "hinglish" if len(words & HINGLISH_MARKERS) >= 2 else "en"


# Intent keywords across English, Hinglish, Hindi, Kannada, Telugu. Order = priority.
INTENT_KEYWORDS: list[tuple[str, list[str]]] = [
    ("FOOD_SAFETY", ["sick", "vomit", " ill ", "fell ill", "hospital", "food poison", "insect", "cockroach", "worm", "hair in",
                     "fungus", "fungal", "mould", "mold", "contamin", "allerg", "rash", "beemar", "ulti",
                     "बीमार", "उल्टी", "कीड़ा", "ಅನಾರೋಗ್ಯ", "ಹುಳು", "అనారోగ్య", "పురుగు", "వాంతి"]),
    ("EXPIRED_ITEM", ["expired", "expiry", "expire", "best before", "use by", "एक्सपायर", "पुराना", "ಅವಧಿ ಮುಗಿದ",
                      "ಎಕ್ಸ್‌ಪೈರ್", "గడువు ముగిసిన", "ఎక్స్‌పైర్"]),
    ("PAYMENT_ISSUE", ["charged twice", "double charge", "charged 2", "two times", "debited twice", "deducted twice",
                       "do baar", "2 baar", "paisa kat", "paise kat", "दो बार", "पैसे कट", "ಎರಡು ಬಾರಿ", "రెండుసార్లు",
                       "payment failed", "extra charge", "overcharged"]),
    ("RIDER_COMPLAINT", ["rude", "misbehav", "abus", "shout", "threat", "badtameez", "harass", "drunk",
                         "बदतमीज़", "बदतमीज", "ಅಸಭ್ಯ", "దురుసు", "asked for extra money", "demanded extra"]),
    ("REFUND_STATUS", ["refund status", "my refund", "refund not", "refund yet", "refund still", "refund kab", "refund nahi",
                       "when will i get", "paisa wapas kab", "paise wapas kab", "रिफंड", "ರೀಫಂಡ್", "రీఫండ్"]),
    ("WRONG_ITEM", ["wrong item", "different item", "wrong product", "galat", "गलत", "ತಪ್ಪು", "తప్పు"]),
    ("DAMAGED_ITEM", ["damaged", "broken", "leak", "crushed", "torn", "spilled", "toota", "tuta", "phat", "टूटा",
                      "फटा", "ಒಡೆದ", "ಹಾಳಾದ", "పగిలిన", "లీక్"]),
    ("POOR_QUALITY", ["rotten", "stale", "bad quality", "spoiled", "spoilt", "smell", "sade", "sada", "sadi", "kharab",
                      "खराब", "सड़े", "ಕೊಳೆತ", "కుళ్ళిన", "పాడైన"]),
    ("MISSING_ITEM", ["missing", "not in the bag", "didn't get", "did not get", "didnt get", "not received",
                      "nahi mila", "nahi aaya", "नहीं मिला", "नहीं आया", "ಬಂದಿಲ್ಲ", "ಸಿಕ್ಕಿಲ್ಲ", "రాలేదు", "దొరకలేదు"]),
    ("WHERE_IS_MY_ORDER", ["where is", "where's", " late", "not arrived", "still waiting", "how long", "not yet delivered",
                           "kab aayega", "kahan hai", "kab tak", "कहाँ", "कब आएगा", "ಎಲ್ಲಿದೆ", "ಯಾವಾಗ", "ఎక్కడ", "ఎప్పుడు"]),
]

# Words customers use for products (any language) -> words that appear in catalogue names.
ITEM_SYNONYMS = {
    "bread": ["bread", "ब्रेड", "ಬ್ರೆಡ್", "బ్రెడ్", "pav"],
    "milk": ["milk", "doodh", "दूध", "ಹಾಲು", "పాలు"],
    "tomato": ["tomato", "tamatar", "टमाटर", "ಟೊಮೇಟೊ", "టమాటా"],
    "oil": ["oil", "tel ", "तेल", "ಎಣ್ಣೆ", "నూనె"],
    "formula": ["formula", "nan pro", "baby food", "infant"],
    "wipes": ["wipes", "pampers"],
    "dairy milk silk": ["chocolate", "dairy milk", "silk", "cadbury"],
    "eggs": ["egg", "anda", "ande", "अंडे", "ಮೊಟ್ಟೆ", "గుడ్లు"],
    "paneer": ["paneer", "पनीर"],
    "curd": ["curd", "dahi", "दही", "ಮೊಸರು", "పెరుగు"],
    "banana": ["banana", "kela", "केला", "ಬಾಳೆ", "అరటి"],
    "butter": ["butter", "makhan", "मक्खन"],
    "atta": ["atta", "aata", "आटा", "flour"],
}

ANGRY = ["!!", "worst", "pathetic", "disgusting", "useless", "fraud", "cheat", "never again", "bakwas", "बकवास"]


def match_item_words(text: str, item_names: list[str]) -> list[str]:
    t = text.lower()
    hits = []
    for name in item_names:
        low = name.lower()
        words = [w for w in re.findall(r"[a-z]+", low) if len(w) > 3]
        if any(re.search(rf"\b{w}\b", t) for w in words):
            hits.append(name)
            continue
        for key, syns in ITEM_SYNONYMS.items():
            if key in low and any(s in t for s in syns):
                hits.append(name)
                break
    return hits


def understand(text: str, item_names: list[str]) -> TicketUnderstanding:
    low = text.lower()
    intent, conf = "OTHER", 0.3
    for name, kws in INTENT_KEYWORDS:
        if any(k.lower() in low for k in kws):
            intent, conf = name, 0.75
            break
    items = match_item_words(text, item_names)
    # "nahi aaya" / "ಬಂದಿಲ್ಲ" with no product named usually means the whole order hasn't come.
    if intent == "MISSING_ITEM" and not items:
        intent = "WHERE_IS_MY_ORDER"
    health = intent == "FOOD_SAFETY" or any(w in low for w in ["baby", "infant", "बच्चे", "ಮಗು", "పాప", "బిడ్డ"]) and intent in {"EXPIRED_ITEM", "POOR_QUALITY", "DAMAGED_ITEM"}
    sentiment = "angry" if any(a in low for a in ANGRY) else ("upset" if intent != "WHERE_IS_MY_ORDER" else "calm")
    return TicketUnderstanding(
        language=detect_language(text), intent=intent, items_mentioned=items, sentiment=sentiment,
        mentions_health_risk=bool(health), confidence=conf,
        summary=f"[keyword fallback] {intent.replace('_', ' ').lower()}" + (f" about {', '.join(items)}" if items else ""),
    )
