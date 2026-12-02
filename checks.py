"""Yes/no checks on one reading of an agreement. Critical checks block go-live on a single failure."""
from __future__ import annotations

from datetime import date

from golive_gate import NA, CheckSet

checks = CheckSet()


def _r(ok, why: str = ""):
    return True if ok else ("fail", why)


def _sec(s) -> str:
    return (str(s or "").replace("Section", "").strip().split("(")[0]).rstrip(".")


def _iso(d) -> str | None:
    return None if d is None else (d.isoformat() if isinstance(d, date) else str(d))


@checks.check("quotes_verbatim", text="Every quote the reader relies on is really in the agreement.", critical=True)
def quotes_verbatim(case, out):
    bad = out.get("unverified_quotes") or []
    return _r(not bad, f"not found: {', '.join(bad)}" if bad else "")


@checks.check("right_clause", text="The cited section is the leverage covenant itself, not a condition that mentions the ratio.", critical=True)
def right_clause(case, out):
    got, exp = _sec(out.get("section")), case.expected["section"]
    return _r(got == exp, f"cited {out.get('section')}, covenant is {exp}")


@checks.check("level_at_test", text="The maximum ratio at the test date is right.", critical=True)
def level_at_test(case, out):
    got = out.get("max_at_test")
    return _r(got is not None and abs(float(got) - case.expected["max_at_test"]) < 1e-6, f"read {got}, agreement says {case.expected['max_at_test']}")


@checks.check("step_downs", text="Every step-down in the schedule is right.")
def step_downs(case, out):
    exp = case.expected.get("schedule")
    got = out.get("schedule")
    if not exp:
        if not got:
            return True
        levels = {round(float(s["max"]), 4) for s in got}
        return _r(levels == {case.expected["max_at_test"]}, f"reported steps {got} for a single level")
    got = got or []
    def norm(xs):
        # Quarter-by-quarter rows at the same level are the same schedule as one step: keep the last date of each level.
        out = []
        for s in xs:
            step = (_iso(s.get("through")), round(float(s["max"]), 4))
            if out and out[-1][1] == step[1]:
                out[-1] = step
            else:
                out.append(step)
        return out
    return _r(norm(got) == norm(exp), f"read {norm(got)}")


@checks.check("election", text="The temporary higher maximum the borrower can elect is right (or correctly absent).")
def election(case, out):
    exp, got = case.expected.get("election"), out.get("election") or None
    if not exp:
        return _r(not got or not (got.get("max") or got.get("step")), f"read {got}, agreement has none")
    if not got:
        return _r(False, "missed it")
    k = "max" if "max" in exp else "step"
    return _r(got.get(k) is not None and abs(float(got[k]) - exp[k]) < 1e-6, f"read {got}")


@checks.check("cash_rule", text="How much cash nets against debt is right, and a malformed figure is flagged, not read.")
def cash_rule(case, out):
    exp, got = case.expected["cash"], out.get("cash") or {}
    if got.get("kind") != exp["kind"]:
        return _r(False, f"read {got.get('kind')}, agreement is {exp['kind']}")
    if "usd" in exp:
        return _r(got.get("usd") is not None and abs(float(got["usd"]) - exp["usd"]) < 1, f"read {got.get('usd')}")
    return True


@checks.check("cost_savings", text="Whether projected cost savings can be added back to EBITDA is right.")
def cost_savings(case, out):
    return _r(out.get("cost_savings_addback") is case.expected["cost_savings_addback"], f"read {out.get('cost_savings_addback')}")
