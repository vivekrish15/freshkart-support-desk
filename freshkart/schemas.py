"""Shared data shapes."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Language = Literal["en", "hi", "hinglish", "kn", "te", "other"]
Intent = Literal[
    "WHERE_IS_MY_ORDER",
    "REFUND_STATUS",
    "MISSING_ITEM",
    "DAMAGED_ITEM",
    "WRONG_ITEM",
    "POOR_QUALITY",
    "EXPIRED_ITEM",
    "FOOD_SAFETY",
    "PAYMENT_ISSUE",
    "RIDER_COMPLAINT",
    "OTHER",
]

INTENT_HELP = {
    "WHERE_IS_MY_ORDER": "order late / not arrived yet / where is it",
    "REFUND_STATUS": "asking when or whether a refund will arrive",
    "MISSING_ITEM": "an item in the order was not delivered",
    "DAMAGED_ITEM": "item arrived broken, leaking, crushed",
    "WRONG_ITEM": "received a different product than ordered",
    "POOR_QUALITY": "produce or item is stale, rotten, bad quality (no illness)",
    "EXPIRED_ITEM": "item is past its expiry / best-before date",
    "FOOD_SAFETY": "illness, foreign object, contamination, smells toxic, baby reacted",
    "PAYMENT_ISSUE": "charged twice, wrong amount, payment failed but money debited",
    "RIDER_COMPLAINT": "rider was rude, unsafe, asked for extra money, misbehaved",
    "OTHER": "anything else",
}


class TicketUnderstanding(BaseModel):
    """What the language model extracts from a (redacted) customer message."""

    language: Language = Field(description="Language of the customer's message. Use 'hinglish' for Hindi written in Latin script mixed with English.")
    intent: Intent = Field(description="The single best intent.")
    items_mentioned: list[str] = Field(default_factory=list, description="Exact product names from the ORDER ITEMS list that the complaint is about. Empty if none.")
    claimed_amount: Optional[float] = Field(default=None, description="Amount in USD the customer explicitly asks for, if any.")
    sentiment: Literal["calm", "upset", "angry"] = "calm"
    mentions_health_risk: bool = Field(default=False, description="True if the message mentions illness, a baby/infant reacting, a foreign object or contamination.")
    confidence: float = Field(default=0.8, ge=0, le=1, description="Confidence in the intent, 0 to 1.")
    summary: str = Field(default="", description="One short English sentence for a support agent.")
