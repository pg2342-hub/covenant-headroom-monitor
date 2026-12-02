# covenant-headroom-monitor

Covenant headroom on real SEC filings. Claude reads each borrower's credit agreement and finds the maximum net leverage covenant, the step-downs, the cash netting rule and the EBITDA addbacks, quoting the agreement for every term. Code checks each quote against the agreement before a term is used. DuckDB then computes headroom each quarter from the borrower's XBRL numbers.

[![ci](https://github.com/pg2342-hub/covenant-headroom-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/pg2342-hub/covenant-headroom-monitor/actions/workflows/ci.yml)

Demo: https://pranavgudise.dev/covenant-headroom-monitor/

## What it does

1. **Read the terms.** For each of 12 public borrowers, Claude gets the agreement filed on EDGAR and three lookups: keyword search, read a definition, read a section. It must cite the covenant section itself. Most agreements name the same ratio in acquisition conditions, incremental debt tests and pricing grids, and those are the wrong answer.
2. **Guard what it claims.** `monitor/guard.py` keeps a term only if its quote is verbatim in the agreement and states the number; a term whose quote is not in the agreement is dropped before the headroom math. A dollar figure written wrong in the agreement (one has `$10,000,0000`) is never read as a number: the cash rule becomes `ambiguous` and goes to a person.
3. **Compute headroom.** `monitor/db.py` builds last-twelve-month EBITDA from discrete quarters (10-Q cash flow lines are year to date, so a quarter is often a difference), net debt under each agreement's own cash rule, the level in force on each quarter-end, headroom in turns, the EBITDA cushion and the change from the quarter before. Every number keeps the XBRL tag and filing it came from.
4. **Gate it.** A hand-checked answer key (`data/eval_cases.yml`) grades the reader with [golive-gate](https://pypi.org/project/golive-gate/). Wrong clause, wrong level or an invented quote is critical: one is a NO-GO.

## Results

Three recorded live runs of Claude (`runs/claude`), graded against the hand-checked key: **GO, 36 of 36 readings right, no critical errors**, $5.67 in API cost for all 36 at list price, about 13 seconds per agreement. The keyword reader finds the right clause and level in 6 of 12 agreements and gets every term right in none: **NO-GO**. Reports are in `reports/claude` and `reports/rules`; the headroom table is `reports/monitor.json`.

Two things to read the result with. The 12 agreements are a development set: the reader's prompt was written with them in view, so a new set of agreements is the real test. And the step-down check was loosened after the runs were recorded: runs 1 and 2 listed Redwire's table quarter by quarter (3.25x through March and again through June), which is the same schedule as the key, so the check now merges consecutive quarters at the same level before comparing. Under the original check the score was 34 of 36; a wrong level or a wrong last date still fails.

## What it does not do

Covenant EBITDA can't be rebuilt from public numbers. The monitor uses operating income plus D&A plus stock compensation as a proxy and says so. The flags are read-only: an analyst checks each one against the compliance certificate.

## Run it

```bash
pip install -r requirements.txt
python -m pytest -q tests                                   # offline, synthetic fixture
golive run golive.yml --agent agent:rules_agent --out reports/rules        # keyword baseline
golive run golive.yml --agent agent:claude_replay --out reports/claude     # recorded Claude runs
python scripts/run_monitor.py                              # headroom table from the last run
```

Live runs: `python scripts/record_claude.py --runs 3` with `ANTHROPIC_API_KEY` set. Data: `python scripts/fetch_edgar.py` with `SEC_USER_AGENT` set to a name and contact, as SEC asks. Both also run as GitHub Actions (`fetch.yml`, `claude.yml`).

## Layout

| Path | What |
|---|---|
| `monitor/doc.py` | the agreement and its three lookups |
| `monitor/reader.py` | the Claude tool loop |
| `monitor/guard.py` | what a reading is allowed to claim |
| `monitor/baseline.py` | the keyword reader a team might script first |
| `monitor/financials.py` | discrete quarters from XBRL company facts |
| `monitor/db.py` | DuckDB tables and the headroom SQL |
| `checks.py`, `gate.yml` | the eval and the go-live gate |
