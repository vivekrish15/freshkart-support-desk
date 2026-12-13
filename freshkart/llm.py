"""GPT-4o-mini via OpenRouter (or OpenAI directly), through LangChain.

Two small calls per ticket: (1) understand the redacted message as structured JSON,
(2) write the reply from PII-free facts. If the model is unavailable, the caller
falls back to fallback.py / templates.py and the ticket is still handled.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from .config import get_settings
from .cost_model import llm_cost
from .schemas import INTENT_HELP, TicketUnderstanding
from .templates import LANG_NAMES

# Once auth/credit fails, stop trying for this process (no point paying a timeout per ticket).
_disabled_reason: str | None = None


@dataclass
class LLMCall:
    ok: bool
    tokens_in: int = 0
    tokens_out: int = 0
    ms: int = 0
    error: str = ""
    model: str = ""

    @property
    def cost(self) -> float:
        return llm_cost(self.tokens_in, self.tokens_out)


@dataclass
class LLMStatus:
    available: bool
    provider: str
    model: str
    reason: str = ""
    extra: dict = field(default_factory=dict)


def status() -> LLMStatus:
    s = get_settings()
    if s.offline or s.provider == "none":
        return LLMStatus(False, s.provider, s.model, "offline mode / no API key")
    if _disabled_reason:
        return LLMStatus(False, s.provider, s.model, _disabled_reason)
    return LLMStatus(True, s.provider, s.model)


def reset() -> None:
    global _disabled_reason
    _disabled_reason = None


def _client(max_tokens: int):
    from langchain_openai import ChatOpenAI

    s = get_settings()
    kw = dict(model=s.model, api_key=s.api_key, temperature=0, timeout=8, max_retries=0, max_tokens=max_tokens)
    if s.base_url:
        kw["base_url"] = s.base_url
        kw["default_headers"] = {"X-Title": "FreshKart Support Desk POC"}
    return ChatOpenAI(**kw)


def _handle_error(e: Exception) -> str:
    global _disabled_reason
    msg = str(e)
    name = type(e).__name__
    if name in {"AuthenticationError", "PermissionDeniedError"} or "credit" in msg.lower() or "quota" in msg.lower():
        _disabled_reason = f"{name}: " + ("no credits / quota on this API key" if "credit" in msg.lower() or "quota" in msg.lower() else "invalid API key")
    return f"{name}: {msg[:160]}"


def _usage(raw) -> tuple[int, int]:
    u = getattr(raw, "usage_metadata", None) or {}
    return int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))


UNDERSTAND_SYSTEM = """You classify customer-support messages for FreshKart, an Indian 15-minute grocery delivery app.
Messages may be in English, Hindi, Hinglish, Kannada or Telugu. Personal data has been replaced by tokens like [PHONE_1].
Intents:
{intents}
Rules: pick exactly one intent. items_mentioned must use exact names from ORDER ITEMS. Set mentions_health_risk true
for illness, a baby/infant product problem, a foreign object or contamination. Do not invent facts."""


def understand(redacted_text: str, item_names: list[str], channel: str) -> tuple[TicketUnderstanding | None, LLMCall]:
    st = status()
    if not st.available:
        return None, LLMCall(False, error=st.reason)
    t0 = time.perf_counter()
    try:
        chain = _client(300).with_structured_output(TicketUnderstanding, include_raw=True, method="function_calling")
        intents = "\n".join(f"- {k}: {v}" for k, v in INTENT_HELP.items())
        out = chain.invoke([
            ("system", UNDERSTAND_SYSTEM.format(intents=intents)),
            ("user", f"CHANNEL: {channel}\nORDER ITEMS: {json.dumps(item_names)}\nMESSAGE: {redacted_text}"),
        ])
        tin, tout = _usage(out["raw"])
        ms = int((time.perf_counter() - t0) * 1000)
        if out.get("parsed") is None:
            return None, LLMCall(False, tin, tout, ms, f"parse error: {out.get('parsing_error')}", get_settings().model)
        return out["parsed"], LLMCall(True, tin, tout, ms, model=get_settings().model)
    except Exception as e:  # network, auth, quota, timeout
        return None, LLMCall(False, ms=int((time.perf_counter() - t0) * 1000), error=_handle_error(e))


REPLY_SYSTEM = """You write FreshKart customer-support replies.
Write in {lang}. Maximum 60 words, warm and direct, no greeting line, no sign-off.
Start with the placeholder {{CUSTOMER}} followed by a comma. Use ONLY the facts given; never promise refunds,
coupons or timelines that are not in FACTS. Amounts are in US dollars with a $ sign.
If OUTCOME is HUMAN_COPILOT or FOOD_SAFETY_ALERT, say a specialist will reply within 2 minutes, and for food safety
ask them not to use the product."""


def write_reply(lang: str, outcome: str, action: str, facts: dict) -> tuple[str | None, LLMCall]:
    st = status()
    if not st.available:
        return None, LLMCall(False, error=st.reason)
    t0 = time.perf_counter()
    try:
        raw = _client(160).invoke([
            ("system", REPLY_SYSTEM.format(lang=LANG_NAMES.get(lang, "English"))),
            ("user", f"OUTCOME: {outcome}\nACTION TAKEN: {action}\nFACTS: {json.dumps(facts, default=str)}"),
        ])
        tin, tout = _usage(raw)
        return str(raw.content).strip(), LLMCall(True, tin, tout, int((time.perf_counter() - t0) * 1000), model=get_settings().model)
    except Exception as e:
        return None, LLMCall(False, ms=int((time.perf_counter() - t0) * 1000), error=_handle_error(e))
