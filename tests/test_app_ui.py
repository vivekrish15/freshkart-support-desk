"""Drives the real Streamlit app headlessly (streamlit.testing AppTest)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from freshkart import audit


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "DB_PATH", tmp_path / "audit.db")
    monkeypatch.setenv("FRESHKART_OFFLINE", "1")  # deterministic: no network in UI tests


def _app():
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def test_app_renders_all_tabs():
    at = _app()
    assert [t.label for t in at.tabs] == ["💬 Support Desk", "📋 Ops Console", "🏗️ Architecture", "💰 Business Case"]
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Human $/ticket today"] == "$0.095"
    assert metrics["All-in $/ticket today"] == "$0.292"


def test_send_baby_formula_ticket_raises_food_safety_alert():
    at = _app()
    at.selectbox[0].set_value("Expired baby formula (the August incident)").run()
    send = next(b for b in at.button if b.label == "Send ticket")
    send.click().run()
    assert not at.exception, at.exception
    md = " ".join(m.value for m in at.markdown)
    assert "Food-safety alert" in md and "R1_FOOD_SAFETY" in md
    assert any("B-NAN-0925" in e.value for e in at.error)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["LLM cost"].startswith("$0.0")


def test_run_all_presets_selftest_passes():
    at = _app()
    next(b for b in at.sidebar.button if b.label.startswith("Run all")).click().run()
    assert not at.exception, at.exception
    assert any("11/11 matched" in e.label for e in at.expander)
    # Ops console now has data
    labels = {m.label: m.value for m in at.metric}
    assert labels["Tickets"] == "11"
    assert labels["Food-safety alerts"] == "1"
