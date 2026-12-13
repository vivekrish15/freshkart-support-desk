"""Audit log (SQLite): every decision with its reason, rules fired and policy version.

Only redacted text is stored. This is what lets Ops see why each decision was made.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "audit.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
  ticket_id TEXT PRIMARY KEY, created_at TEXT, channel TEXT, order_id TEXT, language TEXT,
  intent TEXT, confidence REAL, sentiment TEXT, outcome TEXT, reason_code TEXT, reason_text TEXT,
  rules_fired TEXT, action TEXT, refund_amount REAL, coupon_amount REAL, policy_version TEXT,
  understanding_mode TEXT, reply_mode TEXT, tokens_in INTEGER, tokens_out INTEGER, llm_cost REAL,
  ack_ms INTEGER, total_ms INTEGER, pii_redacted INTEGER, redacted_text TEXT, summary TEXT, reply TEXT
);
CREATE TABLE IF NOT EXISTS alerts (
  alert_id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, ticket_id TEXT, batch_id TEXT, sku TEXT,
  item_name TEXT, expiry_date TEXT, batch_expired INTEGER, units_on_shelf INTEGER, dark_stores TEXT,
  action TEXT, status TEXT
);
"""


@contextmanager
def _conn(db: Path | None = None):
    """Open, commit on success, always close."""
    c = sqlite3.connect(db or DB_PATH)
    try:
        c.executescript(SCHEMA)
        yield c
        c.commit()
    finally:
        c.close()


def log_ticket(row: dict, alert: dict | None = None, db: Path | None = None) -> None:
    row = {**row, "rules_fired": json.dumps(row.get("rules_fired", []))}
    with _conn(db) as c:
        cols = ",".join(row)
        c.execute(f"INSERT OR REPLACE INTO tickets ({cols}) VALUES ({','.join('?' * len(row))})", list(row.values()))
        if alert:
            c.execute(
                "INSERT INTO alerts (created_at,ticket_id,batch_id,sku,item_name,expiry_date,batch_expired,"
                "units_on_shelf,dark_stores,action,status) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (row["created_at"], row["ticket_id"], alert["batch_id"], alert["sku"], alert["item_name"],
                 alert["expiry_date"], int(alert["batch_expired"]), alert["units_on_shelf"],
                 ", ".join(alert["dark_stores"]), alert["action"], "OPEN"),
            )


def tickets(db: Path | None = None) -> pd.DataFrame:
    with _conn(db) as c:
        return pd.read_sql("SELECT * FROM tickets ORDER BY created_at DESC", c)


def alerts(db: Path | None = None) -> pd.DataFrame:
    with _conn(db) as c:
        return pd.read_sql("SELECT * FROM alerts ORDER BY alert_id DESC", c)


def clear(db: Path | None = None) -> None:
    with _conn(db) as c:
        c.execute("DELETE FROM tickets")
        c.execute("DELETE FROM alerts")
