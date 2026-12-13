import pytest

from freshkart import policy
from freshkart.cost_model import Assumptions, business_case, future, llm_cost, today
from freshkart.mock_systems import fetch_context
from freshkart.pii import redact
from freshkart.schemas import TicketUnderstanding as U


def decide(order_id, **kw):
    kw.setdefault("language", "en")
    kw.setdefault("confidence", 0.9)
    return policy.decide(U(**kw), fetch_context(order_id))


# ---------------- policy: the brief's "always a human" rules ----------------

def test_baby_formula_expired_is_food_safety_alert_not_refund():
    d = decide("O1004", intent="EXPIRED_ITEM", items_mentioned=["NAN PRO infant formula"])
    assert d.outcome == policy.FOOD_SAFETY_ALERT
    assert d.refund_amount == 0
    assert d.alert["batch_id"] == "B-NAN-0925" and d.alert["batch_expired"]
    assert d.alert["units_on_shelf"] == 40
    assert "R2_BABY_PRODUCT" in d.rules_fired


def test_expired_batch_caught_even_if_customer_only_says_damaged():
    d = decide("O1004", intent="DAMAGED_ITEM", items_mentioned=["Nestle NAN PRO 1 Infant Formula 400g"])
    assert d.outcome == policy.FOOD_SAFETY_ALERT


def test_baby_product_goes_to_human():
    d = decide("O1004", intent="DAMAGED_ITEM", items_mentioned=["Pampers Baby Wipes"])
    assert d.outcome == policy.HUMAN_COPILOT and d.reason_code == "R2_BABY_PRODUCT"


def test_health_risk_always_food_safety():
    d = decide("O1009", intent="POOR_QUALITY", items_mentioned=["Tomato"], mentions_health_risk=True)
    assert d.outcome == policy.FOOD_SAFETY_ALERT


def test_refund_over_12_goes_to_human():
    d = decide("O1006", intent="DAMAGED_ITEM", items_mentioned=["Fortune Sunflower Oil 5L"])
    assert d.outcome == policy.HUMAN_COPILOT and d.reason_code == "R6_REFUND_OVER_CAP"
    assert d.refund_amount == 0


def test_payment_dispute_goes_to_human():
    d = decide("O1005", intent="PAYMENT_ISSUE")
    assert d.outcome == policy.HUMAN_COPILOT and d.reason_code == "R3_PAYMENT_DISPUTE"
    assert "2 charges" in d.reason_text


def test_rider_complaint_goes_to_human():
    d = decide("O1007", intent="RIDER_COMPLAINT")
    assert d.outcome == policy.HUMAN_COPILOT and d.reason_code == "R4_RIDER_COMPLAINT"


def test_suspected_fraud_goes_to_human():
    d = decide("O1008", intent="MISSING_ITEM", items_mentioned=["Cadbury Dairy Milk Silk"])
    assert d.outcome == policy.HUMAN_COPILOT and d.reason_code == "R5_SUSPECTED_FRAUD"
    assert "R7_EVIDENCE_CONFLICT" in d.rules_fired


def test_low_confidence_goes_to_human():
    d = decide("O1001", intent="WHERE_IS_MY_ORDER", confidence=0.3)
    assert d.outcome == policy.HUMAN_COPILOT and d.reason_code == "R8_UNCLEAR"


# ---------------- policy: automatic resolutions ----------------

def test_wismo_auto_with_late_coupon():
    d = decide("O1001", intent="WHERE_IS_MY_ORDER")
    assert d.outcome == policy.AUTO_RESOLVE and d.reason_code == "A1_WISMO"
    assert d.facts["eta_min"] == 11 and d.coupon_amount == policy.LATE_COUPON_USD


def test_refund_status_auto():
    d = decide("O1002", intent="REFUND_STATUS")
    assert d.outcome == policy.AUTO_RESOLVE and d.facts["refund_ref"] == "RFND-UPI-55120"


def test_small_missing_item_with_missing_scan_auto_refunds():
    d = decide("O1003", intent="MISSING_ITEM", items_mentioned=["bread"])
    assert d.outcome == policy.AUTO_RESOLVE and d.refund_amount == 0.55


def test_poor_quality_produce_auto_refunds():
    d = decide("O1009", intent="POOR_QUALITY", items_mentioned=["tomato"])
    assert d.outcome == policy.AUTO_RESOLVE and d.refund_amount == 0.90


def test_same_case_same_outcome():
    a = decide("O1003", intent="MISSING_ITEM", items_mentioned=["bread"])
    b = decide("O1003", intent="MISSING_ITEM", items_mentioned=["bread"])
    assert a.to_dict() == b.to_dict()


# ---------------- PII ----------------

def test_pii_redaction_and_restore():
    text = "Hi I am Ananya Rao, call me on +91 98450 12345 or ananya.rao@example.com, card 4111 1111 1111 1111"
    r = redact(text, known_names=["Ananya Rao"])
    for secret in ["98450", "ananya.rao@example.com", "4111", "Ananya"]:
        assert secret not in r.text
    assert r.restore(r.text) == text


def test_pii_does_not_eat_ordinary_words():
    r = redact("I am upset, my bread is missing from O1003")
    assert r.text == "I am upset, my bread is missing from O1003" and r.count == 0


# ---------------- cost model ----------------

def test_today_cost_per_ticket_matches_brief():
    t = today(Assumptions())
    assert t["tickets_month"] == 660_000
    assert t["labour_month"] == 63_000
    assert t["labour_per_ticket"] == pytest.approx(0.0955, abs=1e-4)
    assert t["all_in_per_ticket"] == pytest.approx(0.2924, abs=1e-4)
    assert t["capacity_gap_ratio"] > 2  # structurally understaffed


def test_llm_spend_under_two_cents():
    assert llm_cost(2400, 400) < 0.02
    assert future(Assumptions())["llm_per_ticket"] < 0.02


def test_business_case_positive():
    bc = business_case(Assumptions())
    assert bc["future"]["all_in_month"] < bc["today"]["all_in_month"]
    assert bc["payback_months"] < 12
