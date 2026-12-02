"""Build the monitor: guarded terms from the last recorded run, XBRL numbers, DuckDB headroom.

Writes reports/monitor.json (last four quarters per borrower), reports/terms.json and
reports/lineage.json. Uses the answer-key-free path: only what the reader produced and the guard kept.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent import CASES  # noqa: E402
from monitor import db, guard  # noqa: E402
from monitor.doc import Agreement  # noqa: E402


def main(run: str = "runs/claude/run3.jsonl") -> None:
    path = ROOT / run
    if not path.exists():
        path = sorted((ROOT / "runs" / "claude").glob("run*.jsonl"))[-1]
    terms = {}
    for line in path.read_text().splitlines():
        rec = json.loads(line)
        terms[rec["ticker"]] = guard.apply(Agreement.load(rec["ticker"]), rec["proposal"])
    (ROOT / "reports").mkdir(exist_ok=True)
    con = db.build(terms, list(CASES), path=str(ROOT / "reports" / "monitor.duckdb"))
    rows = db.latest(con)
    db.dump(rows, ROOT / "reports" / "monitor.json")
    (ROOT / "reports" / "terms.json").write_text(json.dumps(terms, indent=1, default=str))
    last = {}
    for r in rows:
        if r["recency"] == 1:
            last[r["ticker"]] = db.lineage(con, r["ticker"], str(r["period_end"]))
    db.dump(last, ROOT / "reports" / "lineage.json")
    for r in rows:
        if r["recency"] == 1:
            print(f"{r['ticker']:5} {r['period_end']} lev {r['leverage'] if r['leverage'] is None else round(r['leverage'],2)} max {r['max_level']} headroom {None if r['headroom_x'] is None else round(r['headroom_x'],2)}x")


if __name__ == "__main__":
    main(*sys.argv[1:])
