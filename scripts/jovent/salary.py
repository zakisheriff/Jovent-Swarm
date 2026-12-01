"""Salary parsing, period normalisation and (approximate) currency conversion."""

from __future__ import annotations

import json
import os
import re

PERIOD_FACTORS = {"hour": 2080, "day": 260, "week": 52, "month": 12, "year": 1}

# Approximate USD value of 1 unit. Overridable with $JOVENT_FX_FILE (JSON {"EUR": 1.08, ...}).
# Conversions are always reported as approximate; hard filters only compare across currencies
# with a tolerance (see matching.py).
DEFAULT_FX_TO_USD = {
    "USD": 1.0, "EUR": 1.08, "GBP": 1.27, "CAD": 0.73, "AUD": 0.66, "NZD": 0.60, "SGD": 0.74,
    "INR": 0.012, "LKR": 0.0033, "PKR": 0.0036, "AED": 0.27, "SAR": 0.27, "QAR": 0.27,
    "JPY": 0.0067, "CNY": 0.14, "HKD": 0.13, "CHF": 1.12, "SEK": 0.095, "NOK": 0.094, "DKK": 0.145,
    "PLN": 0.25, "BRL": 0.18, "MXN": 0.055, "ZAR": 0.055, "NGN": 0.00065, "KES": 0.0077,
    "MYR": 0.22, "PHP": 0.017, "IDR": 0.000063, "THB": 0.029, "VND": 0.00004, "BDT": 0.0084,
}
SYMBOLS = {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP", "₹": "INR", "¥": "JPY", "Rs": "LKR",
           "S$": "SGD", "A$": "AUD", "C$": "CAD", "CA$": "CAD", "AU$": "AUD", "NZ$": "NZD", "R$": "BRL"}


def fx_table() -> dict[str, float]:
    path = os.environ.get("JOVENT_FX_FILE")
    if path and os.path.exists(path):
        with open(path) as fh:
            return {**DEFAULT_FX_TO_USD, **json.load(fh)}
    return DEFAULT_FX_TO_USD


_PERIOD_RE = [
    ("hour", r"(per|an|/|a)\s*(hour|hr)\b|hourly|/h\b|p/h\b"),
    ("day", r"(per|a|/)\s*day\b|daily|/d\b"),
    ("week", r"(per|a|/)\s*(week|wk)\b|weekly|/w\b"),
    ("month", r"(per|a|/)\s*(month|mo|mth)\b|monthly|/m\b|pcm\b|p\.?m\.?\b"),
    ("year", r"(per|a|/)\s*(year|yr|annum)\b|annual(ly)?|yearly|p\.?a\.?\b|/y\b|/yr\b"),
]
_AMOUNT = r"(\d{1,3}(?:[,\s]\d{3})+|\d+(?:\.\d+)?)\s*([kKmM])?(?![a-zA-Z])"


def _num(s: str, suffix: str | None) -> float:
    v = float(re.sub(r"[,\s]", "", s))
    if suffix and suffix.lower() == "k":
        v *= 1_000
    elif suffix and suffix.lower() == "m":
        v *= 1_000_000
    return v


def detect_currency(text: str) -> str | None:
    for code in sorted(DEFAULT_FX_TO_USD, key=len, reverse=True):
        if re.search(rf"\b{code}\b", text, re.I):
            return code
    for sym in sorted(SYMBOLS, key=len, reverse=True):
        if sym in text:
            return SYMBOLS[sym]
    return None


def detect_period(text: str, amount: float | None = None) -> str | None:
    for period, pat in _PERIOD_RE:
        if re.search(pat, text, re.I):
            return period
    return None


def parse_salary(text: str | None) -> dict | None:
    """Parse a salary string. Returns None when no amount is present. Never guesses currency —
    unknown currency/period stay ``None`` and the record is flagged ``uncertain``."""
    if not text or not re.search(r"\d", text):
        return None
    t = text.replace("–", "-").replace("—", "-")
    nums = [(m, _num(m.group(1), m.group(2))) for m in re.finditer(_AMOUNT, t)]
    nums = [(m, v) for m, v in nums if v >= 1]
    if not nums:
        return None
    lo = nums[0][1]
    hi = nums[1][1] if len(nums) > 1 and re.search(r"-|to|and", t[nums[0][0].end():nums[1][0].start()]) else lo
    # "40-50k": suffix only on the second number
    if nums[0][0].group(2) is None and len(nums) > 1 and nums[1][0].group(2) and hi > 1000 and lo < 1000:
        lo = _num(nums[0][0].group(1), nums[1][0].group(2))
    currency = detect_currency(t)
    period = detect_period(t)
    uncertain = currency is None or period is None
    return {"min": min(lo, hi), "max": max(lo, hi), "currency": currency, "period": period,
            "raw": text.strip(), "uncertain": uncertain}


def to_annual(amount: float, period: str | None) -> float | None:
    if amount is None or period not in PERIOD_FACTORS:
        return None
    return amount * PERIOD_FACTORS[period]


def convert(amount: float, from_cur: str | None, to_cur: str | None) -> float | None:
    if amount is None or not from_cur or not to_cur:
        return None
    if from_cur == to_cur:
        return amount
    fx = fx_table()
    if from_cur not in fx or to_cur not in fx:
        return None
    return amount * fx[from_cur] / fx[to_cur]


def normalise(amount: float, currency: str | None, period: str | None, *, to_currency: str, to_period: str) -> dict:
    annual = to_annual(amount, period)
    conv = convert(annual, currency, to_currency) if annual is not None else None
    if conv is None:
        return {"value": None, "approximate": True, "reason": "unknown currency or period"}
    return {"value": round(conv / PERIOD_FACTORS[to_period], 2), "approximate": currency != to_currency,
            "currency": to_currency, "period": to_period}
