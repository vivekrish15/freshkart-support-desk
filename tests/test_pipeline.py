import pytest

from freshkart import audit, llm, pipeline
from freshkart.presets import PRESETS
from freshkart.schemas import TicketUnderstanding


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "DB_PATH", tmp_path / "audit.db")


@pytest.mark.parametrize("p", PRESETS, ids=[p["label"] for p in PRESETS])
def test_presets_reach_expected_outcome_offline(p):
    r = pipeline.handle_ticket(p["text"], p["order_id"], p["channel"], use_llm=False)
    assert r.decision.outcome == p["expect"], r.decision.reason_text
    assert r.decision.reason_code == p["expect_code"]
    assert r.ack_within_sla and r.within_budget
    assert len(r.steps) == 8


def test_pii_never_reaches_model_or_audit(monkeypatch):
    seen = {}

    def fake_understand(text, items, channel):
        seen["text"] = text
        return None, llm.LLMCall(False, error="stub")

    monkeypatch.setattr(llm, "understand", fake_understand)
    p = PRESETS[3]  # baby formula, contains name + email
    r = pipeline.handle_ticket(p["text"], p["order_id"], p["channel"], use_llm=True)
    assert "priya.nair@example.com" not in seen["text"] and "Priya" not in seen["text"]
    row = audit.tickets().iloc[0]
    assert "priya.nair@example.com" not in row["redacted_text"] and "Priya" not in row["reply"]
    assert r.understanding_mode == "keyword-fallback"


def test_llm_path_with_stub(monkeypatch):
    u = TicketUnderstanding(language="hinglish", intent="POOR_QUALITY", items_mentioned=["Tomato Hybrid 1kg"],
                            sentiment="upset", confidence=0.95, summary="Rotten tomatoes")
    monkeypatch.setattr(llm, "understand", lambda *a: (u, llm.LLMCall(True, 900, 80, 400, model="gpt-4o-mini")))
    monkeypatch.setattr(llm, "write_reply",
                        lambda *a: ("{CUSTOMER}, sorry! $0.90 refund ho gaya.", llm.LLMCall(True, 300, 40, 300, model="gpt-4o-mini")))
    r = pipeline.handle_ticket("tamatar sade hue the", "O1009", use_llm=True)
    assert r.decision.outcome == "AUTO_RESOLVE" and r.decision.refund_amount == 0.90
    assert r.reply.startswith("Rohit,")
    assert r.tokens_in == 1200 and r.llm_cost == pytest.approx(llm.llm_cost(1200, 120))
    assert r.within_budget


def test_audit_and_alert_logged():
    p = PRESETS[3]
    pipeline.handle_ticket(p["text"], p["order_id"], p["channel"], use_llm=False)
    a = audit.alerts()
    assert len(a) == 1 and a.iloc[0]["batch_id"] == "B-NAN-0925"
    t = audit.tickets()
    assert t.iloc[0]["policy_version"] and t.iloc[0]["reason_code"] == "R1_FOOD_SAFETY"
