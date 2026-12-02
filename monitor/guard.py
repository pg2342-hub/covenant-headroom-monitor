"""Code decides what the reader's answer is allowed to claim.

The model proposes covenant terms with a verbatim quote for each one. A term is accepted only if
its quote is really in the agreement and the number it states appears in that quote. A dollar
figure written in a malformed way (such as $10,000,0000) is never read as a number: the cash rule
becomes "ambiguous" and goes to a person.
"""
from __future__ import annotations

import re

from .doc import Agreement

MALFORMED_USD = re.compile(r"\$\s?\d{1,3}(?:,\d{3})*,\d{4,}|\$\s?\d{1,3}(?:,\d{3})*,\d{1,2}(?!\d)")
CASH_KINDS = {"cap", "none", "floor", "conditional_cap", "ambiguous"}


def _num_forms(x: float) -> set[str]:
    s = f"{x:.2f}"
    return {s, s.replace(".", ":"), f"{x:.1f}", s.rstrip("0").rstrip(".")}


def _usd_forms(usd: float) -> set[str]:
    n = int(round(usd))
    return {f"{n:,}", f"${n:,}", f"{n / 1e6:g} million"}


def apply(doc: Agreement, proposal: dict) -> dict:
    out = {k: proposal.get(k) for k in ("section", "max_at_test", "schedule", "election", "cash", "cost_savings_addback")}
    out["needs_review"] = list(proposal.get("needs_review") or [])
    ev = proposal.get("evidence") or {}
    out["evidence"] = ev
    problems: list[str] = []

    unverified = [k for k, q in ev.items() if q and not doc.contains(q)]
    for k in unverified:
        problems.append(f"quote for {k} is not in the agreement")
    out["unverified_quotes"] = unverified
    # A term whose quote is not in the agreement is dropped, not just flagged: nothing downstream may use it.
    if "covenant" in unverified:
        out["max_at_test"], out["schedule"] = None, None
    if "cash" in unverified:
        out["cash"] = {"kind": "ambiguous", "usd": None}
    if "election" in unverified:
        out["election"] = None

    cov = ev.get("covenant") or ""
    m = out.get("max_at_test")
    if m is None:
        problems.append("no maximum level")
    elif cov and not any(f in cov for f in _num_forms(float(m))):
        problems.append(f"covenant quote does not state {m}")

    cash = out.get("cash") or {}
    kind = cash.get("kind")
    cq = ev.get("cash") or ""
    if kind not in CASH_KINDS:
        problems.append(f"unknown cash rule {kind!r}")
    if MALFORMED_USD.search(cq):
        out["cash"] = {"kind": "ambiguous", "usd": None}
        out["needs_review"].append(f"malformed dollar figure in the cash definition: {MALFORMED_USD.search(cq).group(0)}")
    elif kind in ("cap", "floor", "conditional_cap"):
        usd = cash.get("usd")
        if not usd or not any(f in cq for f in _usd_forms(float(usd))):
            problems.append("cash quote does not state the dollar figure")

    out["guard_problems"] = problems
    out["status"] = "ready" if not problems and not out["needs_review"] else "review"
    return out
