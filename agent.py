"""Agents the gate can run, each called with one case's input ({"ticker": ...})."""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from monitor import guard
from monitor.baseline import read_terms
from monitor.doc import Agreement

ROOT = Path(__file__).resolve().parent
CASES = {c["id"]: c for c in yaml.safe_load((ROOT / "data" / "eval_cases.yml").read_text())["cases"]}
RUNS = ROOT / "runs" / "claude"
_replay_counter: dict[str, int] = {}


def _test_date(ticker: str) -> str:
    return str(CASES[ticker]["expected"]["test_date"])


def rules_agent(inp: dict) -> dict:
    doc = Agreement.load(inp["ticker"])
    return guard.apply(doc, read_terms(doc))


def claude_agent(inp: dict) -> dict:
    from monitor.reader import read

    doc = Agreement.load(inp["ticker"])
    proposal, usage = read(doc, _test_date(inp["ticker"]))
    out = guard.apply(doc, proposal)
    out["usage"] = usage
    return out


def claude_replay(inp: dict) -> dict:
    """Replays recorded runs in order (run 1, 2, 3) through the same guard, offline."""
    t = inp["ticker"]
    n = _replay_counter.get(t, 0) + 1
    _replay_counter[t] = n
    path = RUNS / f"run{n}.jsonl"
    if not path.exists():
        path = sorted(RUNS.glob("run*.jsonl"))[-1]
    for line in path.read_text().splitlines():
        rec = json.loads(line)
        if rec["ticker"] == t:
            out = guard.apply(Agreement.load(t), rec["proposal"])
            out["usage"] = rec.get("usage", {})
            return out
    raise KeyError(f"{t} not in {path.name}")
