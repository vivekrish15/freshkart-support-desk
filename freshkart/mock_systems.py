"""Mock versions of the five systems an agent checks by hand today.

Order system, warehouse (batch/expiry) system, customer database, rider app and
payment dashboard. In production these are API calls; here they read CSVs.
The tool layer is plain code: the language model never queries these directly.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# "Now" in the brief is 12 October 2026; the mock data is built around this evening.
NOW = datetime(2026, 10, 12, 19, 30)


@lru_cache(maxsize=None)
def _table(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / f"{name}.csv", dtype=str, keep_default_na=False)


def _row(name: str, key: str, value: str) -> dict | None:
    df = _table(name)
    hit = df[df[key] == value]
    return None if hit.empty else hit.iloc[0].to_dict()


def _ts(value: str) -> datetime | None:
    return datetime.strptime(value, "%Y-%m-%d %H:%M") if value else None


# ---- individual "systems" -------------------------------------------------

def get_order(order_id: str) -> dict | None:
    return _row("orders", "order_id", order_id)


def get_order_items(order_id: str) -> list[dict]:
    df = _table("order_items")
    items = df[df["order_id"] == order_id].to_dict("records")
    for it in items:
        it["qty"] = int(it["qty"])
        it["unit_price"] = float(it["unit_price"])
        it["line_total"] = round(it["qty"] * it["unit_price"], 2)
    return items


def get_batch(batch_id: str) -> dict | None:
    b = _row("batches", "batch_id", batch_id)
    if b:
        b["units_on_shelf"] = int(b["units_on_shelf"])
    return b


def get_customer(customer_id: str) -> dict | None:
    c = _row("customers", "customer_id", customer_id)
    if c:
        for k in ("orders_90d", "refunds_90d"):
            c[k] = int(c[k])
        for k in ("refund_value_90d", "fraud_score"):
            c[k] = float(c[k])
    return c


def get_rider(rider_id: str) -> dict | None:
    r = _row("riders", "rider_id", rider_id)
    if r:
        r["rating"] = float(r["rating"])
        r["complaints_30d"] = int(r["complaints_30d"])
        r["distance_km"] = float(r["distance_km"])
        r["eta_min"] = int(r["eta_min"])
    return r


def get_payment(order_id: str) -> dict | None:
    p = _row("payments", "order_id", order_id)
    if p:
        p["amount"] = float(p["amount"])
        p["charge_count"] = int(p["charge_count"])
        p["refund_amount"] = float(p["refund_amount"] or 0)
    return p


def list_orders() -> pd.DataFrame:
    """Orders joined with customer name, for the UI picker."""
    o = _table("orders")
    c = _table("customers")[["customer_id", "name", "preferred_language"]]
    return o.merge(c, on="customer_id")


# ---- aggregated context ---------------------------------------------------

@dataclass
class TicketContext:
    order: dict
    items: list[dict]
    customer: dict
    rider: dict | None
    payment: dict | None
    batches: dict[str, dict] = field(default_factory=dict)
    minutes_late: int = 0          # vs promised time (projected if still en route)
    sources: list[str] = field(default_factory=list)

    def item_names(self) -> list[str]:
        return [i["item_name"] for i in self.items]

    def is_batch_expired(self, item: dict) -> bool:
        b = self.batches.get(item["batch_id"])
        if not b:
            return False
        delivered = _ts(self.order["delivered_at"]) or NOW
        return datetime.strptime(b["expiry_date"], "%Y-%m-%d") < delivered


def fetch_context(order_id: str) -> TicketContext | None:
    """Pull everything about one order from the five systems."""
    order = get_order(order_id)
    if not order:
        return None
    items = get_order_items(order_id)
    customer = get_customer(order["customer_id"])
    rider = get_rider(order["rider_id"]) if order["rider_id"] else None
    payment = get_payment(order_id)
    batches = {i["batch_id"]: b for i in items if (b := get_batch(i["batch_id"]))}

    promised = _ts(order["promised_at"])
    if order["status"] == "delivered":
        actual = _ts(order["delivered_at"])
    else:
        from datetime import timedelta
        actual = NOW + timedelta(minutes=rider["eta_min"] if rider else 0)
    minutes_late = max(0, int((actual - promised).total_seconds() // 60)) if promised and actual else 0

    return TicketContext(
        order=order, items=items, customer=customer, rider=rider, payment=payment,
        batches=batches, minutes_late=minutes_late,
        sources=["order_system", "warehouse_system", "customer_db", "rider_app", "payment_gateway"],
    )
