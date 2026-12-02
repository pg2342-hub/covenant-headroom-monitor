"""The model step: Claude reads one credit agreement with three lookup tools and proposes the covenant terms.

It must find the financial covenant itself (not one of the many conditions elsewhere that mention
the same ratio), follow the definitions behind it, and quote the exact words for every term.
monitor.guard then decides what stands.
"""
from __future__ import annotations

import json
import os
import time

from .doc import TOOL_SPECS, Agreement

MODEL = os.environ.get("MONITOR_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("MONITOR_EFFORT", "medium")
PRICE_IN, PRICE_OUT = 4.0 / 1e6, 20.0 / 1e6  # USD per token, list price, for the cost column
MAX_TURNS = 16

_LEVEL = {"type": "object", "properties": {
    "through": {"type": ["string", "null"], "description": "Last quarter-end (YYYY-MM-DD) this maximum applies to; null for 'and thereafter'."},
    "max": {"type": "number"}}, "required": ["through", "max"]}

SUBMIT = {
    "name": "submit_terms",
    "description": "Submit the covenant terms once you have read them. Call it exactly once.",
    "input_schema": {
        "type": "object",
        "properties": {
            "section": {"type": "string", "description": "Section number of the maximum net leverage covenant itself, such as 7.11(a)."},
            "max_at_test": {"type": "number", "description": "Maximum net leverage ratio that applies at the test date you were given."},
            "schedule": {"type": ["array", "null"], "items": _LEVEL, "description": "Every level in order if the maximum steps down over time; null if one level applies throughout."},
            "election": {"type": ["object", "null"], "description": "A temporary higher maximum the borrower can elect (for example after an acquisition): {\"max\": 3.75}, or {\"step\": 0.5} if it is stated as an increase. null if none.",
                         "properties": {"max": {"type": "number"}, "step": {"type": "number"}}},
            "cash": {"type": "object", "description": "How cash is netted against debt in the ratio.", "properties": {
                "kind": {"type": "string", "enum": ["cap", "none", "floor", "conditional_cap", "ambiguous"],
                         "description": "cap: cash nets up to usd. none: all eligible cash nets, no dollar cap. floor: only cash above usd nets. conditional_cap: the cap applies only in some circumstances (say which in needs_review). ambiguous: the agreement's own figure cannot be read with confidence."},
                "usd": {"type": ["number", "null"]}}, "required": ["kind", "usd"]},
            "cost_savings_addback": {"type": "boolean", "description": "Does Consolidated EBITDA (or Consolidated Adjusted EBITDA) as used in the ratio allow projected cost savings or synergies to be added back?"},
            "needs_review": {"type": "array", "items": {"type": "string"}, "description": "Anything a credit analyst should check: typos, conflicting numbers, conditions."},
            "evidence": {"type": "object", "description": "Verbatim quotes copied from tool results, one per term.", "properties": {
                "covenant": {"type": "string", "description": "The covenant sentence or table that states the level at the test date."},
                "cash": {"type": "string", "description": "The words that say how much cash can be netted."},
                "cost_savings": {"type": "string"},
                "election": {"type": "string"}}, "required": ["covenant", "cash"]},
        },
        "required": ["section", "max_at_test", "schedule", "election", "cash", "cost_savings_addback", "needs_review", "evidence"],
    },
}

SYSTEM = """You are a credit analyst on a direct lending team, reading a borrower's credit agreement to set up covenant monitoring.
Find the maximum total net leverage ratio covenant and the terms that decide how it is calculated. Use the tools; do not rely on memory.

How to read it well:
- The ratio is named in many places: acquisition conditions, incremental debt tests, pricing grids, compliance certificates. Only the financial covenant section itself (often titled Financial Covenants or Maximum Consolidated Total Net Leverage Ratio) sets the covenant. Make sure the section you cite is that one.
- If the maximum steps down over time, give every level and read off the one that applies at the test date.
- Follow the definitions: the ratio's definition, the debt or net debt definition, and the cash definition it points to. Report how much cash can be netted.
- Check whether the EBITDA definition used in the ratio lets the borrower add back projected cost savings or synergies.
- Agreements contain typos. If a number is malformed or two numbers conflict, do not guess: say so in needs_review, and use the ambiguous cash rule if the cash figure itself is malformed.
- Every quote in evidence must be copied exactly from a tool result.
When done, call submit_terms once."""


def read(doc: Agreement, test_date: str, client=None) -> tuple[dict, dict]:
    import anthropic

    client = client or anthropic.Anthropic()
    messages = [{"role": "user", "content": f"Borrower {doc.ticker}. Test date: the quarter ending {test_date} (or the first test date, if the covenant is first tested later)."}]
    usage = {"model": MODEL, "input_tokens": 0, "output_tokens": 0, "turns": 0}
    t0 = time.time()
    proposal = None
    for _ in range(MAX_TURNS):
        msg = client.beta.messages.create(
            model=MODEL,
            max_tokens=8000,
            system=SYSTEM,
            tools=[*TOOL_SPECS, SUBMIT],
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": EFFORT},
            messages=messages,
        )
        usage["turns"] += 1
        usage["model"] = msg.model
        usage["input_tokens"] += msg.usage.input_tokens
        usage["output_tokens"] += msg.usage.output_tokens
        if msg.stop_reason == "refusal":
            raise RuntimeError("model declined the request")
        messages.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in msg.content]})
        uses = [b for b in msg.content if b.type == "tool_use"]
        if not uses:
            messages.append({"role": "user", "content": "Call submit_terms with the terms."})
            continue
        results = []
        for u in uses:
            if u.name == "submit_terms":
                proposal = dict(u.input)
                results.append({"type": "tool_result", "tool_use_id": u.id, "content": "received"})
            else:
                out = doc.call(u.name, dict(u.input))
                results.append({"type": "tool_result", "tool_use_id": u.id, "content": json.dumps(out)})
        if proposal is not None:
            break
        messages.append({"role": "user", "content": results})
    usage["latency_s"] = round(time.time() - t0, 2)
    usage["cost_usd"] = round(usage["input_tokens"] * PRICE_IN + usage["output_tokens"] * PRICE_OUT, 5)
    usage["tool_calls"] = list(doc.calls)
    if proposal is None:
        proposal = {"section": None, "max_at_test": None, "schedule": None, "election": None,
                    "cash": {"kind": None, "usd": None}, "cost_savings_addback": None,
                    "needs_review": ["reader did not submit terms"], "evidence": {}}
    return proposal, usage
