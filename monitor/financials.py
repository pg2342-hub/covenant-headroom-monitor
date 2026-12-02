"""Quarterly numbers from SEC XBRL company facts, as discrete quarters and balance-sheet points.

10-Q cash flow lines (depreciation, stock compensation) are year to date, so a quarter is often a
difference of two cumulative facts. Every value keeps the XBRL tag and the filing it came from.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
XBRL = ROOT / "data" / "xbrl"

FLOW_TAGS = {
    "operating_income": ["OperatingIncomeLoss"],
    "d_and_a": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                "DepreciationAmortizationAndAccretionNet", "DepreciationAmortizationAndOther"],
    "stock_comp": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
}
STOCK_TAGS = {
    "debt": ["LongTermDebt", "DebtLongtermAndShorttermCombinedAmount", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"],
    "debt_noncurrent": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
    "debt_current": ["LongTermDebtCurrent", "DebtCurrent"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
}


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _facts(cf: dict, tag: str) -> list[dict]:
    units = cf.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {})
    rows = units.get("USD", [])
    best: dict[tuple, dict] = {}
    for r in rows:
        if r.get("form") not in ("10-Q", "10-K", "10-Q/A", "10-K/A"):
            continue
        key = (r.get("start"), r["end"])
        if key not in best or r.get("filed", "") > best[key].get("filed", ""):
            best[key] = r
    return list(best.values())


def discrete_quarters(cf: dict, tag: str) -> dict[str, tuple[float, str]]:
    """period_end -> (value for that quarter, how it was derived)."""
    facts = [f for f in _facts(cf, tag) if f.get("start")]
    by_end: dict[str, list[dict]] = {}
    for f in facts:
        by_end.setdefault(f["end"], []).append(f)
    ends = sorted(by_end)
    out: dict[str, tuple[float, str]] = {}
    for e in ends:
        E = _d(e)
        direct = [f for f in by_end[e] if 80 <= (E - _d(f["start"])).days <= 100]
        if direct:
            f = direct[0]
            out[e] = (float(f["val"]), f"{tag} {f['start']} to {e} ({f['accn']})")
            continue
        # cumulative difference: same start, previous quarter end
        for f in sorted(by_end[e], key=lambda f: f["start"]):
            S = f["start"]
            prev = [g for p in ends if 80 <= (E - _d(p)).days <= 100 for g in by_end[p] if g["start"] == S]
            if prev:
                g = prev[0]
                out[e] = (float(f["val"]) - float(g["val"]), f"{tag} {S} to {e} minus {S} to {g['end']} ({f['accn']})")
                break
    return out


def point(cf: dict, tag: str) -> dict[str, tuple[float, str]]:
    return {f["end"]: (float(f["val"]), f"{tag} at {f['end']} ({f['accn']})") for f in _facts(cf, tag) if not f.get("start")}


def load(ticker: str, folder: Path = XBRL) -> dict:
    return json.loads((folder / f"{ticker}.json").read_text(encoding="utf-8"))


def rows(ticker: str, cf: dict) -> tuple[list[tuple], list[tuple]]:
    """(quarterly flow rows, balance rows) as (ticker, item, date, value, source)."""
    flows, stocks = [], []
    for item, tags in FLOW_TAGS.items():
        for tag in tags:
            q = discrete_quarters(cf, tag)
            if q:
                flows += [(ticker, item, e, v, src) for e, (v, src) in q.items()]
                break
    for item, tags in STOCK_TAGS.items():
        for tag in tags:
            p = point(cf, tag)
            if p:
                stocks += [(ticker, item, e, v, src) for e, (v, src) in p.items()]
                break
    return flows, stocks


def quarter_before(d: str) -> str:
    return (_d(d) - timedelta(days=91)).isoformat()
