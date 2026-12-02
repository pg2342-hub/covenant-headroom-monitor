"""Offline tests on a small synthetic agreement and synthetic XBRL facts."""
from pathlib import Path

import pytest

from monitor import db, financials, guard
from monitor.baseline import read_terms
from monitor.doc import Agreement

FIX = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def syn():
    return Agreement.load("SYN", FIX)


def test_definition_stops_at_next_term(syn):
    d = syn.definition("Consolidated Total Net Debt")
    assert "$25,000,000" in d.text and "Leverage Ratio\" means" not in d.text


def test_section_skips_table_of_contents(syn):
    hits = syn.section("7.11")
    assert hits and "greater than 3.50" in hits[-1].text


def test_baseline_takes_the_acquisition_condition(syn):
    out = read_terms(syn)
    assert out["max_at_test"] == 2.75  # the decoy, which is why the agent exists


def test_guard_accepts_a_quoted_proposal(syn):
    p = {"section": "7.11(a)", "max_at_test": 3.5, "schedule": None, "election": None,
         "cash": {"kind": "cap", "usd": 25_000_000}, "cost_savings_addback": True, "needs_review": [],
         "evidence": {"covenant": "to be greater than 3.50 to 1.00",
                      "cash": "minus Unrestricted Cash in an amount not to exceed $25,000,000"}}
    out = guard.apply(syn, p)
    assert out["status"] == "ready" and out["guard_problems"] == []


def test_guard_rejects_invented_quote_and_wrong_level(syn):
    p = {"section": "7.11", "max_at_test": 4.0, "cash": {"kind": "none", "usd": None},
         "evidence": {"covenant": "shall not exceed 4.00 to 1.00", "cash": "Unrestricted Cash"}}
    out = guard.apply(syn, p)
    assert out["unverified_quotes"] == ["covenant"]
    assert out["max_at_test"] is None  # dropped, so the headroom SQL never uses it
    assert out["status"] == "review"


def test_guard_flags_malformed_cash_cap():
    bad = Agreement.load("BAD", FIX)
    p = {"section": "7.11", "max_at_test": 3.0, "cash": {"kind": "cap", "usd": 10_000_000},
         "evidence": {"covenant": "to exceed 3.00 to 1.00",
                      "cash": "unrestricted cash in an amount not to exceed $10,000,0000"}}
    out = guard.apply(bad, p)
    assert out["cash"] == {"kind": "ambiguous", "usd": None}
    assert out["status"] == "review"


def test_discrete_quarters_from_year_to_date():
    q = financials.discrete_quarters(financials.load("SYN", FIX), "DepreciationDepletionAndAmortization")
    assert q["2026-06-30"][0] == 10 and q["2026-09-30"][0] == 10
    assert q["2025-12-31"][0] == 10  # 10-K full year minus nine months


def test_headroom_sql():
    terms = {"SYN": {"section": "7.11", "max_at_test": 3.5, "cash": {"kind": "cap", "usd": 25},
                     "cost_savings_addback": True, "status": "ready"}}
    con = db.build(terms, ["SYN"], xbrl_dir=FIX)
    rows = db.latest(con)
    r = [r for r in rows if str(r["period_end"]) == "2026-09-30"][0]
    # LTM operating income 90, LTM D&A 40 -> EBITDA 130; net debt 400 - min(60, 25) = 375
    assert r["ebitda_proxy"] == 130 and r["net_debt"] == 375
    assert r["leverage"] == pytest.approx(375 / 130)
    assert r["headroom_x"] == pytest.approx(3.5 - 375 / 130)
    assert db.lineage(con, "SYN", "2026-09-30")
