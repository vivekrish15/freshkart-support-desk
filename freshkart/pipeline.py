"""handle_ticket(): the L1 architecture, end to end, with a step-by-step trace."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from . import audit, fallback, llm, templates
from .mock_systems import fetch_context
from .pii import redact
from .policy import Decision, decide
from .schemas import TicketUnderstanding

CHANNELS = ["In-app chat", "WhatsApp", "Voice (transcript)"]
ACK_SLA_MS = 3000
LLM_BUDGET_USD = 0.02


@dataclass
class Step:
    n: int
    name: str
    ms: int
    detail: dict
    status: str = "ok"      # ok | fallback | alert | human


@dataclass
class TicketResult:
    ticket_id: str
    channel: str
    order_id: str
    ack: str
    ack_ms: int
    redacted_text: str
    understanding: TicketUnderstanding
    understanding_mode: str
    decision: Decision
    reply: str
    reply_mode: str
    tokens_in: int
    tokens_out: int
    llm_cost: float
    total_ms: int
    steps: list[Step] = field(default_factory=list)
    llm_errors: list[str] = field(default_factory=list)

    @property
    def within_budget(self) -> bool:
        return self.llm_cost < LLM_BUDGET_USD

    @property
    def ack_within_sla(self) -> bool:
        return self.ack_ms < ACK_SLA_MS


def _ms(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


def handle_ticket(text: str, order_id: str, channel: str = "In-app chat", use_llm: bool = True,
                  log: bool = True) -> TicketResult:
    t_start = time.perf_counter()
    steps: list[Step] = []
    errors: list[str] = []

    # 1. Channel intake ----------------------------------------------------
    t0 = time.perf_counter()
    ctx = fetch_context(order_id)
    if ctx is None:
        raise ValueError(f"Unknown order {order_id}")
    first_name = ctx.customer["name"].split()[0]
    intake = {"channel": channel, "order_id": order_id, "chars": len(text)}
    if channel.startswith("Voice"):
        intake["note"] = "Voice: streaming speech-to-text produces this transcript (simulated in POC)"
    steps.append(Step(1, "Channel intake", _ms(t0), intake))

    # 2. Instant acknowledgement (no model) --------------------------------
    t0 = time.perf_counter()
    ack_lang = fallback.detect_language(text)
    ack = templates.ack(ack_lang, first_name, order_id)
    ack_ms = _ms(t_start)
    steps.append(Step(2, "Instant acknowledgement", _ms(t0),
                      {"language_guess": ack_lang, "message": ack, "time_to_first_reply_ms": ack_ms,
                       "sla_ms": ACK_SLA_MS}))

    # 3. PII redaction ------------------------------------------------------
    t0 = time.perf_counter()
    red = redact(text, known_names=[ctx.customer["name"]])
    steps.append(Step(3, "PII redaction", _ms(t0),
                      {"redacted_text": red.text, "items_redacted": red.count,
                       "token_types": sorted({k.strip('[]').rsplit('_', 1)[0] for k in red.mapping})}))

    # 4. Understand ---------------------------------------------------------
    t0 = time.perf_counter()
    item_names = ctx.item_names()
    u, call1 = (None, llm.LLMCall(False, error="LLM switched off in UI"))
    if use_llm:
        u, call1 = llm.understand(red.text, item_names, channel)
    if u is not None:
        mode = f"llm:{call1.model}"
    else:
        if call1.error:
            errors.append(f"understand: {call1.error}")
        u, mode = fallback.understand(red.text, item_names), "keyword-fallback"
    steps.append(Step(4, "Understand", _ms(t0),
                      {"mode": mode, **u.model_dump(), "tokens_in": call1.tokens_in, "tokens_out": call1.tokens_out,
                       **({"llm_error": call1.error} if call1.error else {})},
                      "ok" if mode.startswith("llm") else "fallback"))

    # 5. Fetch context (tools, not the model) -------------------------------
    steps.append(Step(5, "Fetch context", 0, {
        "systems": ctx.sources,
        "order": {k: ctx.order[k] for k in ("status", "dark_store", "promised_at", "delivered_at", "payment_mode", "order_total")},
        "minutes_late": ctx.minutes_late,
        "items": [{"item": i["item_name"], "category": i["category"], "value": i["line_total"],
                   "batch": i["batch_id"], "pick_scan": i["pick_scan"],
                   "batch_expired": ctx.is_batch_expired(i)} for i in ctx.items],
        "customer_risk": {k: ctx.customer[k] for k in ("orders_90d", "refunds_90d", "refund_value_90d", "fraud_score")},
        "rider": {k: (ctx.rider or {}).get(k) for k in ("rider_id", "current_status", "distance_km", "eta_min", "complaints_30d")},
        "payment": {k: (ctx.payment or {}).get(k) for k in ("status", "charge_count", "amount", "refund_amount", "gateway_ref")},
    }))

    # 6. Decide (deterministic policy) ---------------------------------------
    t0 = time.perf_counter()
    d = decide(u, ctx)
    steps.append(Step(6, "Decision engine", _ms(t0), {
        "outcome": d.outcome, "reason_code": d.reason_code, "reason": d.reason_text, "rules_fired": d.rules_fired,
        "action": d.action, "refund_usd": d.refund_amount, "coupon_usd": d.coupon_amount,
        "policy_version": d.policy_version, **({"food_safety_alert": d.alert} if d.alert else {}),
    }, {"AUTO_RESOLVE": "ok", "HUMAN_COPILOT": "human", "FOOD_SAFETY_ALERT": "alert"}[d.outcome]))

    # 7. Reply in the customer's language ------------------------------------
    t0 = time.perf_counter()
    lang = u.language if u.language in templates.ACK else (ctx.customer["preferred_language"] or "en")
    reply, call2 = (None, llm.LLMCall(False, error="LLM switched off in UI"))
    if use_llm and mode.startswith("llm"):
        reply, call2 = llm.write_reply(lang, d.outcome, d.action, d.facts)
    if reply:
        reply = reply.replace("{CUSTOMER}", first_name)   # name re-filled locally, never sent to the model
        reply_mode = f"llm:{call2.model}"
    else:
        if use_llm and call2.error and mode.startswith("llm"):
            errors.append(f"reply: {call2.error}")
        reply, reply_mode = templates.fallback_reply(lang, d.outcome, d.reason_code, d.facts, first_name), "template"
    steps.append(Step(7, "Reply", _ms(t0), {"mode": reply_mode, "language": lang, "reply": reply,
                                             "tokens_in": call2.tokens_in, "tokens_out": call2.tokens_out},
                      "ok" if reply_mode.startswith("llm") else "fallback"))

    # 8. Audit ----------------------------------------------------------------
    tokens_in, tokens_out = call1.tokens_in + call2.tokens_in, call1.tokens_out + call2.tokens_out
    cost = call1.cost + call2.cost
    total_ms = _ms(t_start)
    ticket_id = "T-" + uuid.uuid4().hex[:8].upper()
    row = {
        "ticket_id": ticket_id, "created_at": datetime.now().isoformat(timespec="seconds"), "channel": channel,
        "order_id": order_id, "language": lang, "intent": u.intent, "confidence": u.confidence,
        "sentiment": u.sentiment, "outcome": d.outcome, "reason_code": d.reason_code, "reason_text": d.reason_text,
        "rules_fired": d.rules_fired, "action": d.action, "refund_amount": d.refund_amount,
        "coupon_amount": d.coupon_amount, "policy_version": d.policy_version, "understanding_mode": mode,
        "reply_mode": reply_mode, "tokens_in": tokens_in, "tokens_out": tokens_out, "llm_cost": cost,
        "ack_ms": ack_ms, "total_ms": total_ms, "pii_redacted": red.count, "redacted_text": red.text,
        "summary": u.summary, "reply": reply.replace(first_name, "[NAME]"),
    }
    t0 = time.perf_counter()
    if log:
        audit.log_ticket(row, d.alert)
    steps.append(Step(8, "Audit log", _ms(t0), {"ticket_id": ticket_id, "stored": "redacted text only",
                                                 "llm_cost_usd": round(cost, 6), "tokens": tokens_in + tokens_out}))

    return TicketResult(ticket_id, channel, order_id, ack, ack_ms, red.text, u, mode, d, reply, reply_mode,
                        tokens_in, tokens_out, cost, total_ms, steps, errors)
