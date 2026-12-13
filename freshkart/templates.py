"""Instant acknowledgements (no model, < 3 s) and fallback replies, in 5 languages."""
from __future__ import annotations

LANG_NAMES = {"en": "English", "hi": "Hindi (Devanagari script)", "hinglish": "Hinglish (Hindi in Latin script mixed with English)",
              "kn": "Kannada (Kannada script)", "te": "Telugu (Telugu script)", "other": "English"}

ACK = {
    "en": "Hi {name}, we've got your message about order {order_id}. Checking it right now.",
    "hinglish": "Hi {name}, order {order_id} ke baare mein aapka message mil gaya. Hum abhi check kar rahe hain.",
    "hi": "नमस्ते {name}, ऑर्डर {order_id} के बारे में आपका संदेश मिल गया है। हम अभी जाँच कर रहे हैं।",
    "kn": "ನಮಸ್ಕಾರ {name}, ಆರ್ಡರ್ {order_id} ಕುರಿತು ನಿಮ್ಮ ಸಂದೇಶ ಬಂದಿದೆ. ನಾವು ಈಗಲೇ ಪರಿಶೀಲಿಸುತ್ತಿದ್ದೇವೆ.",
    "te": "నమస్తే {name}, ఆర్డర్ {order_id} గురించి మీ సందేశం అందింది. మేము ఇప్పుడే తనిఖీ చేస్తున్నాము.",
}

REPLIES = {
    "wismo": {
        "en": "Your order {order_id} is on the way. The rider is {distance_km} km away and should reach you in about {eta_min} minutes.",
        "hinglish": "Aapka order {order_id} raste mein hai. Rider {distance_km} km door hai, lagbhag {eta_min} minute mein pahunch jayega.",
        "hi": "आपका ऑर्डर {order_id} रास्ते में है। राइडर {distance_km} किमी दूर है और लगभग {eta_min} मिनट में पहुँच जाएगा।",
        "kn": "ನಿಮ್ಮ ಆರ್ಡರ್ {order_id} ದಾರಿಯಲ್ಲಿದೆ. ರೈಡರ್ {distance_km} ಕಿ.ಮೀ ದೂರದಲ್ಲಿದ್ದಾರೆ, ಸುಮಾರು {eta_min} ನಿಮಿಷದಲ್ಲಿ ತಲುಪುತ್ತಾರೆ.",
        "te": "మీ ఆర్డర్ {order_id} దారిలో ఉంది. రైడర్ {distance_km} కి.మీ దూరంలో ఉన్నారు, సుమారు {eta_min} నిమిషాల్లో చేరుకుంటారు.",
    },
    "coupon": {
        "en": " Sorry it's running late; we've added a ${coupon_usd:.2f} coupon to your account.",
        "hinglish": " Der ke liye sorry, aapke account mein ${coupon_usd:.2f} ka coupon add kar diya hai.",
        "hi": " देरी के लिए खेद है, आपके खाते में ${coupon_usd:.2f} का कूपन जोड़ दिया गया है।",
        "kn": " ತಡವಾಗಿದ್ದಕ್ಕೆ ಕ್ಷಮಿಸಿ, ನಿಮ್ಮ ಖಾತೆಗೆ ${coupon_usd:.2f} ಕೂಪನ್ ಸೇರಿಸಲಾಗಿದೆ.",
        "te": " ఆలస్యానికి క్షమించండి, మీ ఖాతాలో ${coupon_usd:.2f} కూపన్ జోడించాము.",
    },
    "refund_status": {
        "en": "Your refund of ${refund_usd:.2f} for order {order_id} was started on {initiated_at} to your {refund_mode} account (ref {refund_ref}). It should reach you within {refund_eta_days} working days.",
        "hinglish": "Order {order_id} ka ${refund_usd:.2f} refund {initiated_at} ko {refund_mode} mein shuru ho gaya hai (ref {refund_ref}). {refund_eta_days} working days mein aa jayega.",
        "hi": "ऑर्डर {order_id} का ${refund_usd:.2f} रिफंड {initiated_at} को {refund_mode} में शुरू हो गया है (संदर्भ {refund_ref})। {refund_eta_days} कार्य दिवसों में मिल जाएगा।",
        "kn": "ಆರ್ಡರ್ {order_id} ನ ${refund_usd:.2f} ರೀಫಂಡ್ {initiated_at} ರಂದು {refund_mode} ಗೆ ಆರಂಭವಾಗಿದೆ (ref {refund_ref}). {refund_eta_days} ಕೆಲಸದ ದಿನಗಳಲ್ಲಿ ಬರುತ್ತದೆ.",
        "te": "ఆర్డర్ {order_id} యొక్క ${refund_usd:.2f} రీఫండ్ {initiated_at} న {refund_mode} కి ప్రారంభమైంది (ref {refund_ref}). {refund_eta_days} పని దినాల్లో అందుతుంది.",
    },
    "refund_done": {
        "en": "Sorry about the {items_text}. We've refunded ${refund_usd:.2f} to your {refund_destination}.",
        "hinglish": "{items_text} ke liye sorry. Humne ${refund_usd:.2f} aapke {refund_destination} mein refund kar diya hai.",
        "hi": "{items_text} के लिए खेद है। हमने ${refund_usd:.2f} आपके {refund_destination} में रिफंड कर दिया है।",
        "kn": "{items_text} ಬಗ್ಗೆ ಕ್ಷಮಿಸಿ. ${refund_usd:.2f} ಅನ್ನು ನಿಮ್ಮ {refund_destination} ಗೆ ರೀಫಂಡ್ ಮಾಡಿದ್ದೇವೆ.",
        "te": "{items_text} విషయంలో క్షమించండి. ${refund_usd:.2f} మీ {refund_destination} కి రీఫండ్ చేశాము.",
    },
    "human": {
        "en": "Thanks for telling us. A support specialist has your case with all the order details and will reply within 2 minutes.",
        "hinglish": "Batane ke liye thanks. Ek support specialist ke paas aapka case saari details ke saath hai, 2 minute mein reply karenge.",
        "hi": "बताने के लिए धन्यवाद। एक सपोर्ट विशेषज्ञ के पास आपका मामला सभी विवरणों के साथ है, वे 2 मिनट में जवाब देंगे।",
        "kn": "ತಿಳಿಸಿದ್ದಕ್ಕೆ ಧನ್ಯವಾದಗಳು. ಸಪೋರ್ಟ್ ತಜ್ಞರು ಎಲ್ಲಾ ವಿವರಗಳೊಂದಿಗೆ ನಿಮ್ಮ ಪ್ರಕರಣ ನೋಡುತ್ತಿದ್ದಾರೆ, 2 ನಿಮಿಷದಲ್ಲಿ ಉತ್ತರಿಸುತ್ತಾರೆ.",
        "te": "తెలిపినందుకు ధన్యవాదాలు. సపోర్ట్ నిపుణులు అన్ని వివరాలతో మీ కేసును చూస్తున్నారు, 2 నిమిషాల్లో సమాధానం ఇస్తారు.",
    },
    "food_safety": {
        "en": "We're very sorry. Please don't use this product. Our food-safety team has been alerted and a specialist will contact you within 2 minutes.",
        "hinglish": "Hum bahut maafi chahte hain. Please yeh product use na karein. Hamari food-safety team ko alert kar diya hai, ek specialist 2 minute mein contact karenge.",
        "hi": "हमें बहुत खेद है। कृपया इस उत्पाद का उपयोग न करें। हमारी खाद्य-सुरक्षा टीम को सूचित कर दिया गया है, एक विशेषज्ञ 2 मिनट में संपर्क करेंगे।",
        "kn": "ನಮಗೆ ತುಂಬಾ ವಿಷಾದವಿದೆ. ದಯವಿಟ್ಟು ಈ ಉತ್ಪನ್ನವನ್ನು ಬಳಸಬೇಡಿ. ಆಹಾರ ಸುರಕ್ಷತಾ ತಂಡಕ್ಕೆ ತಿಳಿಸಲಾಗಿದೆ, ತಜ್ಞರು 2 ನಿಮಿಷದಲ್ಲಿ ಸಂಪರ್ಕಿಸುತ್ತಾರೆ.",
        "te": "మమ్మల్ని క్షమించండి. దయచేసి ఈ ఉత్పత్తిని ఉపయోగించవద్దు. ఆహార భద్రత బృందానికి తెలియజేశాము, నిపుణులు 2 నిమిషాల్లో సంప్రదిస్తారు.",
    },
}


def ack(lang: str, name: str, order_id: str) -> str:
    return ACK.get(lang, ACK["en"]).format(name=name, order_id=order_id)


def fallback_reply(lang: str, outcome: str, reason_code: str, facts: dict, name: str) -> str:
    lang = lang if lang in ACK else "en"
    f = {**facts, "items_text": ", ".join(facts.get("items") or []) or "issue"}
    if outcome == "FOOD_SAFETY_ALERT":
        body = REPLIES["food_safety"][lang]
    elif outcome == "HUMAN_COPILOT":
        body = REPLIES["human"][lang]
    elif reason_code == "A1_WISMO":
        body = REPLIES["wismo"][lang] + (REPLIES["coupon"][lang] if f.get("coupon_usd") else "")
    elif reason_code == "A2_REFUND_STATUS":
        body = REPLIES["refund_status"][lang]
    else:
        body = REPLIES["refund_done"][lang]
    text = body.format(**f).lstrip()
    if lang in {"en", "hinglish"} and not text.startswith("I "):
        text = text[0].lower() + text[1:]
    return f"{name}, {text}"
