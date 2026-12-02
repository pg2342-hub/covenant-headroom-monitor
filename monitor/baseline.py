"""The keyword reader a team might script first, kept as the baseline.

It takes the first sentence in the body that ties a net leverage ratio to "greater than" or
"exceed" and a number. In half the agreements that sentence is somewhere else that names the ratio
(a pricing grid, an asset sale or excess cash flow sweep, an incremental debt test), not the covenant.
"""
from __future__ import annotations

import re

from .doc import _DEF_OPEN, Agreement

_COV = re.compile(r"[^.]{0,300}net leverage ratio[^.]{0,250}?(?:greater than|exceed)\s*(?:\(?[a-z]\)?\s*[^.]{0,80}?)?(\d\.\d{2})\s*(?:to|:)\s*1", re.I)
# A heading: "Section 7.11" or a bare "7.11" followed by a capitalized title word. Not "3.25 to 1.00".
_SECTION = re.compile(r"(?:Section\s+(\d{1,2}\.\d{1,2})\b|(?<![\d.$])(\d{1,2}\.\d{1,2})\.?\s*(?=[A-Z][a-z]))")
_USD = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})+)")


def read_terms(doc: Agreement) -> dict:
    out: dict = {"section": None, "max_at_test": None, "schedule": None, "election": None,
                 "cash": {"kind": "none", "usd": None}, "cost_savings_addback": False,
                 "needs_review": [], "evidence": {}}
    first_def = _DEF_OPEN.search(doc.text)
    m = _COV.search(doc.text, first_def.start() if first_def else 0)
    if m:
        out["max_at_test"] = float(m.group(1))
        out["evidence"]["covenant"] = m.group(0).strip()
        secs = [a or b for a, b in _SECTION.findall(doc.text[max(0, m.start() - 800): m.end()])]
        out["section"] = secs[-1] if secs else None
    nlr = doc.definition("Consolidated Total Net Leverage Ratio") or doc.definition("Consolidated Net Leverage Ratio")
    if nlr:
        u = _USD.search(nlr.text)
        if u:
            out["cash"] = {"kind": "cap", "usd": float(u.group(1).replace(",", ""))}
            out["evidence"]["cash"] = nlr.text[max(0, u.start() - 120): u.end()]
    out["cost_savings_addback"] = bool(re.search(r"cost savings|synerg", doc.text, re.I))
    return out
