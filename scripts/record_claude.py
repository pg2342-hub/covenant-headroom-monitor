"""Record live Claude readings of every agreement, one file per run, for offline replay in CI."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent import CASES  # noqa: E402
from monitor.doc import Agreement  # noqa: E402
from monitor.reader import read  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--out", default="runs/claude")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    for n in range(1, a.runs + 1):
        lines = []
        for cid, case in CASES.items():
            if a.only and cid not in a.only:
                continue
            doc = Agreement.load(cid)
            try:
                proposal, usage = read(doc, str(case["expected"]["test_date"]))
            except Exception as e:  # noqa: BLE001
                proposal, usage = {"section": None, "needs_review": [f"error: {e}"], "evidence": {}}, {"error": str(e)}
            lines.append(json.dumps({"ticker": cid, "proposal": proposal, "usage": usage}))
            print(f"run {n} {cid}: {proposal.get('section')} {proposal.get('max_at_test')} ${usage.get('cost_usd')} {usage.get('latency_s')}s", flush=True)
        (out / f"run{n}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
