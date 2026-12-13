"""PII redaction: personal data is replaced by tokens before any text reaches a model.

The token map stays inside FreshKart's systems, so the reply can be re-filled locally.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")),
    ("UPI", re.compile(r"\b[\w.-]+@(?:ok)?[a-z]{2,12}\b", re.I)),
    ("CARD", re.compile(r"\b(?:\d[ -]?){13,16}\b")),
    ("PHONE", re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b")),
    ("ADDRESS", re.compile(r"\b(?:flat|house|h\.?no|door no|plot)\s*(?:no\.?)?\s*[\w/-]+[^.\n]{0,60}", re.I)),
]


@dataclass
class Redaction:
    text: str
    mapping: dict[str, str] = field(default_factory=dict)

    @property
    def count(self) -> int:
        return len(self.mapping)

    def restore(self, text: str) -> str:
        for token, value in self.mapping.items():
            text = text.replace(token, value)
        return text


def redact(text: str, known_names: list[str] | None = None) -> Redaction:
    """Replace emails, UPI IDs, card numbers, phone numbers, addresses and known names."""
    mapping: dict[str, str] = {}
    counters: dict[str, int] = {}

    def _token(kind: str, value: str) -> str:
        for tok, val in mapping.items():
            if val == value:
                return tok
        counters[kind] = counters.get(kind, 0) + 1
        tok = f"[{kind}_{counters[kind]}]"
        mapping[tok] = value
        return tok

    out = text
    for kind, pat in _PATTERNS:
        out = pat.sub(lambda m, k=kind: _token(k, m.group(0)), out)

    # Names we know from the customer database (full name and first name).
    for name in known_names or []:
        for part in sorted({name, name.split()[0]}, key=len, reverse=True):
            if len(part) >= 3:
                out = re.sub(rf"\b{re.escape(part)}\b",
                             lambda m: _token("NAME", m.group(0)), out, flags=re.I)

    # "my name is X" style self-introductions.
    # Case-sensitive on the name itself so "I am upset" is not treated as a name.
    out = re.sub(r"\b([Mm]y name is|[Tt]his is|I am|I'm|[Mm]ain)\s+([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)",
                 lambda m: f"{m.group(1)} {_token('NAME', m.group(2))}", out)
    return Redaction(out, mapping)
