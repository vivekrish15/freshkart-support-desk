"""Decision engine: deterministic, versioned rules.

The language model never approves a refund. It only tells us what the customer
is asking about; this module decides, and every decision carries a reason code
so Ops can see why it was made. Same facts in -> same decision out.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .mock_systems import TicketContext
from .schemas import TicketUnderstanding

POLICY_VERSION = "2026.10-v1"

REFUND_AUTO_CAP_USD = 12.00      # brief: refunds above $12 always go to a human
FRAUD_SCORE_THRESHOLD = 0.70
FRAUD_REFUNDS_90D_THRESHOLD = 5
LATE_COUPON_MINUTES = 10
LATE_COUPON_USD = 0.60
MIN_CONFIDENCE = 0.60

AUTO_RESOLVE = "AUTO_RESOLVE"
HUMAN_COPILOT = "HUMAN_COPILOT"
FOOD_SAFETY_ALERT = "FOOD_SAFETY_ALERT"

ITEM_INTENTS = {"MISSING_ITEM", "DAMAGED_ITEM", "WRONG_ITEM", "POOR_QUALITY", "EXPIRED_ITEM", "FOOD_SAFETY"}
REFUNDABLE_INTENTS = {"MISSING_ITEM", "DAMAGED_ITEM", "WRONG_ITEM", "POOR_QUALITY"}

# Rule table (shown in the UI). Order = priority.
RULES = [
    ("R1_FOOD_SAFETY", "Expired item, health risk or food-safety intent -> human + batch alert to QA"),
    ("R2_BABY_PRODUCT", "Any complaint about a Baby Care product -> human"),
    ("R3_PAYMENT_DISPUTE", "Payment issue / double charge -> human"),
    ("R4_RIDER_COMPLAINT", "Complaint about rider behaviour -> human"),
    ("R5_SUSPECTED_FRAUD", f"Fraud score >= {FRAUD_SCORE_THRESHOLD} or >= {FRAUD_REFUNDS_90D_THRESHOLD} refunds in 90 days -> human"),
    ("R6_REFUND_OVER_CAP", f"Refund value above ${REFUND_AUTO_CAP_USD:.2f} -> human"),
    ("R7_EVIDENCE_CONFLICT", "Missing-item claim but pick scan shows item was packed -> human"),
    ("R8_UNCLEAR", f"Intent unclear (confidence < {MIN_CONFIDENCE}) / item not identified / OTHER -> human"),
    ("A1_WISMO", f"Order en route -> share live ETA; > {LATE_COUPON_MINUTES} min late -> ${LATE_COUPON_USD:.2f} coupon"),
    ("A2_REFUND_STATUS", "Refund already initiated -> share reference and ETA"),
    ("A3_SMALL_ITEM_REFUND", f"Missing/damaged/wrong/poor-quality item, evidence OK, <= ${REFUND_AUTO_CAP_USD:.2f} -> refund to original payment"),
]


@dataclass
class Decision:
    outcome: str
    reason_code: str
    reason_text: str
    rules_fired: list[str] = field(default_factory=list)
    action: str = ""                        # what the system does / suggests
    refund_amount: float = 0.0
    coupon_amount: float = 0.0
    items: list[str] = field(default_factory=list)
    facts: dict = field(default_factory=dict)  # PII-free facts for the reply writer
    alert: dict | None = None               # food-safety batch alert
    policy_version: str = POLICY_VERSION

    def to_dict(self) -> dict:
        return asdict(self)


def match_items(names: list[str], ctx: TicketContext) -> list[dict]:
    """Map model-extracted item names to order lines (loose, case-insensitive)."""
    found = []
    for it in ctx.items:
        full = it["item_name"].lower()
        for n in names:
            n = n.lower().strip()
            if n and (n in full or full in n or any(w in full for w in n.split() if len(w) > 3)):
                found.append(it)
                break
    return found


def decide(u: TicketUnderstanding, ctx: TicketContext) -> Decision:
    items = match_items(u.items_mentioned, ctx)
    # If the complaint is item-level and the order has a single line, it can only be that.
    if not items and u.intent in ITEM_INTENTS and len(ctx.items) == 1:
        items = list(ctx.items)
    item_names = [i["item_name"] for i in items]
    claim_value = round(sum(i["line_total"] for i in items), 2)
    expired = [i for i in items if ctx.is_batch_expired(i)]
    cust = ctx.customer
    fired: list[str] = []

    base_facts = {"order_id": ctx.order["order_id"], "items": item_names, "claim_value_usd": claim_value}

    # ---------- R1 food safety (highest priority: protects other customers) ----------
    if u.intent in {"EXPIRED_ITEM", "FOOD_SAFETY"} or u.mentions_health_risk or expired:
        fired.append("R1_FOOD_SAFETY")
        alert = None
        target = expired or items
        if target:
            it = target[0]
            b = ctx.batches.get(it["batch_id"], {})
            alert = {
                "batch_id": it["batch_id"],
                "sku": it["sku"],
                "item_name": it["item_name"],
                "expiry_date": b.get("expiry_date", "unknown"),
                "batch_expired": bool(expired),
                "units_on_shelf": b.get("units_on_shelf", 0),
                "dark_stores": (b.get("dark_stores_stocking") or ctx.order["dark_store"]).split(";"),
                "action": "Block batch in POS, pull from shelves in listed dark stores, notify food-safety team",
            }
        if any(i["category"] == "Baby Care" for i in items):
            fired.append("R2_BABY_PRODUCT")
        return Decision(
            FOOD_SAFETY_ALERT, "R1_FOOD_SAFETY",
            "Food-safety complaint" + (f": batch {expired[0]['batch_id']} expired on "
                                       f"{ctx.batches[expired[0]['batch_id']]['expiry_date']}" if expired else "")
            + ". Batch alert raised; a food-safety specialist must handle the customer.",
            fired, action="Raise batch alert + route to food-safety specialist (priority P1)",
            items=item_names, facts={**base_facts, "handoff": "food_safety_specialist"}, alert=alert,
        )

    # ---------- mandatory human routes ----------
    human: list[tuple[str, str]] = []
    if any(i["category"] == "Baby Care" for i in items):
        human.append(("R2_BABY_PRODUCT", "Complaint involves a baby product"))
    if u.intent == "PAYMENT_ISSUE":
        p = ctx.payment or {}
        detail = f" (gateway shows {p.get('charge_count')} charges)" if p.get("charge_count", 1) > 1 else ""
        human.append(("R3_PAYMENT_DISPUTE", "Payment dispute" + detail))
    if u.intent == "RIDER_COMPLAINT":
        r = ctx.rider or {}
        human.append(("R4_RIDER_COMPLAINT",
                      f"Rider complaint (rider {r.get('rider_id')} has {r.get('complaints_30d', 0)} complaints in 30 days)"))
    if cust["fraud_score"] >= FRAUD_SCORE_THRESHOLD or cust["refunds_90d"] >= FRAUD_REFUNDS_90D_THRESHOLD:
        human.append(("R5_SUSPECTED_FRAUD",
                      f"Fraud signals: score {cust['fraud_score']:.2f}, {cust['refunds_90d']} refunds in 90 days"))
    if u.intent in REFUNDABLE_INTENTS and claim_value > REFUND_AUTO_CAP_USD:
        human.append(("R6_REFUND_OVER_CAP", f"Refund ${claim_value:.2f} is above the ${REFUND_AUTO_CAP_USD:.2f} auto limit"))
    if u.intent == "MISSING_ITEM" and items and all(i["pick_scan"] == "scanned" for i in items):
        human.append(("R7_EVIDENCE_CONFLICT", "Customer says item missing but pick-and-pack scan shows it was packed"))
    if u.intent == "OTHER" or u.confidence < MIN_CONFIDENCE:
        human.append(("R8_UNCLEAR", f"Intent unclear (confidence {u.confidence:.2f})"))
    elif u.intent in REFUNDABLE_INTENTS and not items:
        human.append(("R8_UNCLEAR", "Could not identify which item the complaint is about"))

    if human:
        fired += [c for c, _ in human]
        code, _ = human[0]
        return Decision(
            HUMAN_COPILOT, code, "; ".join(t for _, t in human) + ".", fired,
            action=_suggest(u, ctx, items, claim_value, code),
            items=item_names, facts={**base_facts, "handoff": code},
        )

    # ---------- automatic resolutions ----------
    if u.intent == "WHERE_IS_MY_ORDER":
        fired.append("A1_WISMO")
        o, r = ctx.order, ctx.rider or {}
        if o["status"] == "delivered":
            fired.append("R8_UNCLEAR")
            return Decision(HUMAN_COPILOT, "R8_UNCLEAR",
                            "Customer says order not received but rider marked it delivered; needs a check.",
                            fired, action="Call rider and check GPS at delivery tap before any refund",
                            facts={**base_facts, "handoff": "delivery_check"})
        coupon = LATE_COUPON_USD if ctx.minutes_late > LATE_COUPON_MINUTES else 0.0
        return Decision(
            AUTO_RESOLVE, "A1_WISMO",
            f"Order is {o['status'].replace('_', ' ')}; rider {r.get('distance_km')} km away, ETA {r.get('eta_min')} min"
            + (f"; {ctx.minutes_late} min past promise, goodwill coupon issued" if coupon else ""),
            fired, action="Share live ETA" + (" + issue coupon" if coupon else ""), coupon_amount=coupon,
            facts={**base_facts, "eta_min": r.get("eta_min"), "distance_km": r.get("distance_km"),
                   "minutes_late": ctx.minutes_late, "coupon_usd": coupon},
        )

    if u.intent == "REFUND_STATUS":
        fired.append("A2_REFUND_STATUS")
        p = ctx.payment or {}
        if p.get("status") in {"refund_initiated", "refunded"}:
            return Decision(
                AUTO_RESOLVE, "A2_REFUND_STATUS",
                f"Refund of ${p['refund_amount']:.2f} {p['status'].replace('_', ' ')} on {p['refund_initiated_at']} "
                f"via {p['mode']}, ref {p['gateway_ref']}",
                fired, action="Share refund reference and expected credit date",
                facts={**base_facts, "refund_usd": p["refund_amount"], "refund_ref": p["gateway_ref"],
                       "refund_mode": p["mode"], "refund_eta_days": p["refund_eta_days"],
                       "initiated_at": p["refund_initiated_at"]},
            )
        return Decision(HUMAN_COPILOT, "R8_UNCLEAR", "No refund found for this order.", fired + ["R8_UNCLEAR"],
                        action="Check whether a refund was promised in an earlier ticket",
                        facts={**base_facts, "handoff": "no_refund_found"})

    if u.intent in REFUNDABLE_INTENTS:
        fired.append("A3_SMALL_ITEM_REFUND")
        mode = (ctx.payment or {}).get("mode", "wallet")
        dest = "FreshKart wallet" if mode == "COD" else f"original {mode} payment"
        return Decision(
            AUTO_RESOLVE, "A3_SMALL_ITEM_REFUND",
            f"{u.intent.replace('_', ' ').title()} for {', '.join(item_names)}; value ${claim_value:.2f} "
            f"<= ${REFUND_AUTO_CAP_USD:.2f}; evidence consistent; customer risk low",
            fired, action=f"Refund ${claim_value:.2f} to {dest}", refund_amount=claim_value, items=item_names,
            facts={**base_facts, "refund_usd": claim_value, "refund_destination": dest, "refund_eta_days": 0 if mode in {"wallet", "COD"} else 2},
        )

    return Decision(HUMAN_COPILOT, "R8_UNCLEAR", "No automatic rule applies.", fired + ["R8_UNCLEAR"],
                    action="Agent to review", facts={**base_facts, "handoff": "general"})


def _suggest(u: TicketUnderstanding, ctx: TicketContext, items: list[dict], value: float, code: str) -> str:
    """Suggested next action for the human agent (copilot)."""
    p = ctx.payment or {}
    return {
        "R2_BABY_PRODUCT": "Check batch & product condition with customer; replace or refund after review",
        "R3_PAYMENT_DISPUTE": (f"Verify duplicate capture on {p.get('txn_id')}; if confirmed, reverse ${p.get('amount', 0):.2f}"
                               if p.get("charge_count", 1) > 1 else "Reconcile with gateway before answering"),
        "R4_RIDER_COMPLAINT": "Apologise, log complaint against rider with fleet partner, offer goodwill if warranted",
        "R5_SUSPECTED_FRAUD": "Ask for photo evidence; review refund history before approving anything",
        "R6_REFUND_OVER_CAP": f"Review photo; approve ${value:.2f} refund or replacement if damage confirmed",
        "R7_EVIDENCE_CONFLICT": "Check pick-and-pack CCTV / bag weight before refunding",
        "R8_UNCLEAR": "Ask the customer a clarifying question",
    }.get(code, "Review")
