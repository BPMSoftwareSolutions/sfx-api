"""How much of a company's profit arrives as cash.

Reads the latest annual statements from our statements service and grades the
company's earnings quality by its cash conversion: the cash its operations
brought in, divided by its net income.
"""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable

STATEMENTS = "https://statements.internal.example/v1/statements/{ticker}"
TICKER = re.compile(r"[A-Z][A-Z.]{0,9}")


class Quality(str, Enum):
    STRONG = "STRONG"
    ADEQUATE = "ADEQUATE"
    WEAK = "WEAK"
    LOSS_MAKING = "LOSS_MAKING"
    NO_STATEMENTS = "NO_STATEMENTS"


@dataclass(frozen=True)
class Verdict:
    quality: Quality
    conversion: float | None = None
    free_cash_flow: int | None = None


def read_statements(ticker: str) -> dict[str, Any]:
    with urllib.request.urlopen(STATEMENTS.format(ticker=ticker), timeout=10) as response:
        return json.load(response)


def earnings_quality(
    ticker: str,
    strong_at: float = 1.0,
    weak_below: float = 0.8,
    *,
    read: Callable[[str], dict[str, Any]] = read_statements,
) -> Verdict:
    if not TICKER.fullmatch(ticker):
        raise ValueError(f"not a ticker: {ticker!r}")

    found = read(ticker)
    if found["status"] == "NO_STATEMENTS":
        return Verdict(Quality.NO_STATEMENTS)

    net_income = found["income"]["netIncome"][0]
    from_operations = found["cashFlow"]["operatingCashFlow"][0]
    free_cash_flow = from_operations + found["cashFlow"]["capitalExpenditure"][0]

    if net_income <= 0:
        return Verdict(Quality.LOSS_MAKING, free_cash_flow=free_cash_flow)

    conversion = from_operations / net_income
    if conversion >= strong_at:
        quality = Quality.STRONG
    elif conversion >= weak_below:
        quality = Quality.ADEQUATE
    else:
        quality = Quality.WEAK
    return Verdict(quality, round(conversion, 2), free_cash_flow)
