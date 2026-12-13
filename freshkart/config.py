"""Settings from .env. The key itself is never logged or shown."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    api_key: str
    model: str
    base_url: str | None
    provider: str          # "openrouter" | "openai" | "none"
    offline: bool          # force the rule/keyword fallback


def get_settings() -> Settings:
    key = (os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENAI_API_KEY") or "").strip()
    model = (os.getenv("MODEL") or "openai/gpt-4o-mini").strip()
    offline = os.getenv("FRESHKART_OFFLINE", "").lower() in {"1", "true", "yes"}
    if key.startswith("sk-or-"):
        return Settings(key, model, "https://openrouter.ai/api/v1", "openrouter", offline)
    if key:
        # An OpenAI key: call OpenAI directly; it doesn't use the "openai/" vendor prefix.
        return Settings(key, model.split("/", 1)[-1], None, "openai", offline)
    return Settings("", model, None, "none", True)
