"""Build docs/index.html from the recorded runs, the gate reports and the DuckDB monitor.

    python scripts/build_demo.py && python scripts/demo_chrome.py docs/index.html --repo covenant-headroom-monitor

Two states, one switch: terms read by Claude (checked by the guard) and terms read by the keyword
baseline. Both go through the same headroom SQL, so the page shows what a wrong clause does downstream.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent import CASES  # noqa: E402
from monitor import db, guard  # noqa: E402
from monitor.baseline import read_terms  # noqa: E402
from monitor.doc import Agreement  # noqa: E402

RUN = ROOT / "runs" / "claude" / "run3.jsonl"


def clean(x):
    """No em or en dashes on the page, including inside quotes the model copied or wrote."""
    if isinstance(x, str):
        return re.sub(r"\s*[–—]\s*", ", ", x)
    if isinstance(x, list):
        return [clean(v) for v in x]
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    return x


def num(x, d=2):
    return None if x is None else round(float(x), d)


def monitor_rows(terms: dict) -> dict:
    con = db.build(terms, list(CASES))
    out: dict[str, dict] = {}
    for r in db.latest(con, 4):
        t = r["ticker"]
        o = out.setdefault(t, {"trend": []})
        o["trend"].append({"q": str(r["period_end"]), "headroom": num(r["headroom_x"]), "leverage": num(r["leverage"]), "max": num(r["max_level"])})
        if r["recency"] == 1:
            m = 1e6
            o.update({
                "q": str(r["period_end"]), "leverage": num(r["leverage"]), "max": num(r["max_level"]),
                "headroom": num(r["headroom_x"]), "change": num(r["headroom_change"]), "cushion": num(r["ebitda_cushion"], 3),
                "op": num(r["ltm_operating_income"] / m, 1), "da": num(r["ltm_d_and_a"] / m, 1),
                "sbc": num(r["ltm_stock_comp"] / m, 1), "imp": num(r["ltm_impairment"] / m, 1),
                "ebitda": num(r["ebitda_proxy"] / m, 1),
                "debt": num((r["gross_debt"] or 0) / m, 1), "cash": num((r["cash"] or 0) / m, 1),
                "netted": num((r["cash_netted"] or 0) / m, 1), "net_debt": num((r["net_debt"] or 0) / m, 1),
                "flags": list(r["flags"] or []),
            })
            o["lineage"] = [{"item": x["item"], "date": str(x["date"]), "usd_m": num(x["value"] / 1e6, 1), "source": x["source"]}
                            for x in db.lineage(con, t, str(r["period_end"]))]
    return out


def gate(report: Path) -> dict:
    r = json.loads(report.read_text())
    cases = {}
    for c in r["cases"]:
        runs = []
        for run in c["runs"]:
            v = run["verdicts"]
            crit = [k for k in ("quotes_verbatim", "right_clause", "level_at_test") if v.get(k, {}).get("result") == "fail"]
            fails = {k: x.get("reason", "") for k, x in v.items() if x.get("result") == "fail"}
            runs.append({"state": "crit" if crit else ("pass" if run["passed"] else "fail"), "fails": fails})
        cases[c["id"]] = runs
    return {"decision": r["decision"], "by_run": r["summary"]["by_run"], "cases": cases}


def main() -> None:
    claude_terms, keyword_terms, usage = {}, {}, {}
    for line in RUN.read_text().splitlines():
        rec = json.loads(line)
        claude_terms[rec["ticker"]] = guard.apply(Agreement.load(rec["ticker"]), rec["proposal"])
    runs = [json.loads(l) for n in (1, 2, 3) for l in (ROOT / "runs" / "claude" / f"run{n}.jsonl").read_text().splitlines()]
    cost = sum(r["usage"].get("cost_usd", 0) for r in runs)
    lat = sum(r["usage"].get("latency_s", 0) for r in runs) / len(runs)
    for t in CASES:
        doc = Agreement.load(t)
        keyword_terms[t] = guard.apply(doc, read_terms(doc))
    borrowers = []
    for t, c in CASES.items():
        e = c["expected"]
        borrowers.append({"t": t, "name": c["title"].split(",")[0], "title": c["title"], "group": c["group"],
                          "key": {"section": e["section"], "max": e["max_at_test"], "test_date": str(e["test_date"])}})
    keep = ("section", "max_at_test", "schedule", "election", "cash", "cost_savings_addback", "needs_review", "evidence",
            "status", "guard_problems", "unverified_quotes")
    data = {
        "borrowers": borrowers,
        "states": {
            "claude": {"terms": {t: {k: v.get(k) for k in keep} for t, v in claude_terms.items()},
                       "monitor": monitor_rows(claude_terms), "gate": gate(ROOT / "reports" / "claude" / "results.json")},
            "keyword": {"terms": {t: {k: v.get(k) for k in keep} for t, v in keyword_terms.items()},
                        "monitor": monitor_rows(keyword_terms), "gate": gate(ROOT / "reports" / "rules" / "results.json")},
        },
        "cost_usd": round(cost, 2), "mean_latency_s": round(lat, 1), "runs": 3,
    }
    data = clean(json.loads(json.dumps(data, default=str)))
    page = (ROOT / "docs" / "template.html").read_text(encoding="utf-8")
    page = page.replace("/*DATA*/null", json.dumps(data).replace("</", "<\\/"))
    (ROOT / "docs" / "index.html").write_text(page, encoding="utf-8")
    print("wrote docs/index.html", len(page) // 1024, "KB")


if __name__ == "__main__":
    main()
