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
                "DepreciationAmortizationAndAccretionNet", "DepreciationAmortizationAndOther",
                "CostDepreciationAmortizationAndDepletion", "OtherDepreciationAndAmortization"],
    "stock_comp": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
    # Impairment and restructuring charges, which covenant EBITDA definitions add back. Combined tags first.
    "impairment": ["RestructuringSettlementAndImpairmentProvisions", "RestructuringCostsAndAssetImpairmentCharges",
                   "AssetImpairmentCharges", "GoodwillAndIntangibleAssetImpairment", "GoodwillImpairmentLoss",
                   "ImpairmentOfLongLivedAssetsHeldForUse", "ImpairmentOfIntangibleAssetsExcludingGoodwill"],
}
# Used only for quarters the main tags miss: pre-tax income plus interest, depreciation plus amortization.
PRETAX = ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
          "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"]
INTEREST = ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt", "InterestIncomeExpenseNonoperatingNet"]
DEPRECIATION = ["Depreciation", "DepreciationNonproduction"]
AMORTIZATION = ["AmortizationOfIntangibleAssets"]
STOCK_TAGS = {
    "debt": ["LongTermDebt", "DebtLongtermAndShorttermCombinedAmount", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"],
    "debt_noncurrent": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "LongTermLineOfCredit"],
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
    # A 10-Q missing from company facts leaves a hole. Fill it when a year-to-date fact covers it and
    # every other quarter in that span is known: the missing quarter is the difference.
    for f in sorted(facts, key=lambda f: f["end"]):
        S, E = _d(f["start"]), _d(f["end"])
        n = round((E - S).days / 91)
        if n < 2:
            continue
        inside = sorted(e for e in out if S < _d(e) <= E)
        if len(inside) != n - 1:
            continue
        edges = [S - timedelta(days=1)] + [_d(e) for e in inside] + ([] if f["end"] in out else [E])
        gap = next((a for a, b in zip(edges, edges[1:]) if (b - a).days > 150), None)
        if f["end"] not in out:
            miss = E
        elif gap is not None:
            miss = gap + timedelta(days=91)
        else:
            continue
        val = float(f["val"]) - sum(out[e][0] for e in inside)
        out[miss.isoformat()] = (val, f"{tag} {f['start']} to {f['end']} minus the other quarters in it; quarter-end date estimated ({f['accn']})")
    return out


def point(cf: dict, tag: str) -> dict[str, tuple[float, str]]:
    return {f["end"]: (float(f["val"]), f"{tag} at {f['end']} ({f['accn']})") for f in _facts(cf, tag) if not f.get("start")}


def load(ticker: str, folder: Path = XBRL) -> dict:
    return json.loads((folder / f"{ticker}.json").read_text(encoding="utf-8"))


def _first(cf: dict, tags: list[str], fn) -> dict[str, tuple[float, str]]:
    """Per date, the value from the first tag in priority order that reports it."""
    out: dict[str, tuple[float, str]] = {}
    for tag in tags:
        for e, v in fn(cf, tag).items():
            out.setdefault(e, v)
    return out


def rows(ticker: str, cf: dict) -> tuple[list[tuple], list[tuple]]:
    """(quarterly flow rows, balance rows) as (ticker, item, date, value, source)."""
    flows, stocks = [], []
    for item, tags in FLOW_TAGS.items():
        q = _first(cf, tags, discrete_quarters)
        if item == "operating_income":
            pre, intr = _first(cf, PRETAX, discrete_quarters), _first(cf, INTEREST, discrete_quarters)
            for e in pre.keys() - q.keys():
                if e in intr:
                    i = intr[e][0]
                    i = -i if i < 0 else i  # a net nonoperating tag is negative when it is an expense
                    q[e] = (pre[e][0] + i, f"pre-tax income plus interest: {pre[e][1]}; {intr[e][1]}")
        if item == "d_and_a":
            dep, amo = _first(cf, DEPRECIATION, discrete_quarters), _first(cf, AMORTIZATION, discrete_quarters)
            for e in dep.keys() - q.keys():
                a = amo.get(e, (0.0, "no amortization tag"))
                q[e] = (dep[e][0] + a[0], f"depreciation plus amortization: {dep[e][1]}; {a[1]}")
        flows += [(ticker, item, e, v, src) for e, (v, src) in q.items()]
    for item, tags in STOCK_TAGS.items():
        p = _first(cf, tags, point)
        stocks += [(ticker, item, e, v, src) for e, (v, src) in p.items()]
    return flows, stocks


def quarter_before(d: str) -> str:
    return (_d(d) - timedelta(days=91)).isoformat()
