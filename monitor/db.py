"""Load terms and XBRL numbers into DuckDB and compute headroom with SQL.

The SQL is the monitor: last-twelve-month EBITDA from discrete quarters, net debt under each
agreement's own cash rule, the covenant level that applies on each quarter-end, headroom, and the
change from the quarter before.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb

from . import financials

SQL = r"""
CREATE OR REPLACE VIEW ltm AS
SELECT ticker, item, period_end,
       SUM(value) OVER w AS ltm_value,
       COUNT(*) OVER w AS n_quarters,
       MIN(period_end) OVER w AS first_quarter_end
FROM flows
WINDOW w AS (PARTITION BY ticker, item ORDER BY period_end ROWS BETWEEN 3 PRECEDING AND CURRENT ROW);

-- Four consecutive quarters only: the window must span about nine months of quarter-ends.
CREATE OR REPLACE VIEW ltm_ok AS
SELECT * FROM ltm WHERE n_quarters = 4 AND date_diff('day', first_quarter_end, period_end) BETWEEN 250 AND 300;

CREATE OR REPLACE VIEW ebitda AS
SELECT o.ticker, o.period_end,
       o.ltm_value AS ltm_operating_income,
       d.ltm_value AS ltm_d_and_a,
       COALESCE(s.ltm_value, 0) AS ltm_stock_comp,
       o.ltm_value + d.ltm_value AS ebitda_reported,
       o.ltm_value + d.ltm_value + COALESCE(s.ltm_value, 0) AS ebitda_proxy
FROM ltm_ok o
JOIN ltm_ok d ON d.ticker = o.ticker AND d.period_end = o.period_end AND d.item = 'd_and_a'
LEFT JOIN ltm_ok s ON s.ticker = o.ticker AND s.period_end = o.period_end AND s.item = 'stock_comp'
WHERE o.item = 'operating_income';

CREATE OR REPLACE VIEW debt AS
SELECT ticker, date,
       COALESCE(MAX(value) FILTER (WHERE item = 'debt'),
                COALESCE(MAX(value) FILTER (WHERE item = 'debt_noncurrent'), 0)
                + COALESCE(MAX(value) FILTER (WHERE item = 'debt_current'), 0)) AS gross_debt,
       MAX(value) FILTER (WHERE item = 'cash') AS cash
FROM stocks GROUP BY ticker, date;

-- The level in force on a date: the earliest step whose "through" date is on or after it.
CREATE OR REPLACE VIEW level_on AS
SELECT e.ticker, e.period_end,
       (SELECT l.max_level FROM levels l
         WHERE l.ticker = e.ticker AND (l.through IS NULL OR l.through >= e.period_end)
         ORDER BY l.through NULLS LAST LIMIT 1) AS max_level
FROM ebitda e;

CREATE OR REPLACE VIEW headroom AS
SELECT e.ticker, e.period_end, e.ebitda_reported, e.ebitda_proxy, d.gross_debt, d.cash,
       CASE t.cash_kind
         WHEN 'cap' THEN LEAST(d.cash, t.cash_usd)
         WHEN 'conditional_cap' THEN LEAST(d.cash, t.cash_usd)
         WHEN 'floor' THEN GREATEST(d.cash - t.cash_usd, 0)
         WHEN 'none' THEN d.cash
         ELSE 0 END AS cash_netted,
       lv.max_level
FROM ebitda e
JOIN debt d ON d.ticker = e.ticker AND d.date = e.period_end
JOIN terms t ON t.ticker = e.ticker
JOIN level_on lv ON lv.ticker = e.ticker AND lv.period_end = e.period_end;

CREATE OR REPLACE VIEW monitor AS
SELECT *,
       (gross_debt - cash_netted) AS net_debt,
       CASE WHEN ebitda_proxy > 0 THEN (gross_debt - cash_netted) / ebitda_proxy END AS leverage,
       CASE WHEN ebitda_proxy > 0 THEN max_level - (gross_debt - cash_netted) / ebitda_proxy END AS headroom_x,
       CASE WHEN ebitda_proxy > 0 THEN 1 - ((gross_debt - cash_netted) / max_level) / ebitda_proxy END AS ebitda_cushion,
       CASE WHEN ebitda_reported > 0 THEN (gross_debt - cash_netted) / ebitda_reported END AS leverage_no_addbacks
FROM headroom;

CREATE OR REPLACE VIEW monitor_trend AS
SELECT *,
       headroom_x - LAG(headroom_x) OVER (PARTITION BY ticker ORDER BY period_end) AS headroom_change,
       ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY period_end DESC) AS recency
FROM monitor;
"""


def build(terms: dict[str, dict], tickers: list[str], xbrl_dir: Path = financials.XBRL, path: str = ":memory:") -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(path)
    con.execute("CREATE OR REPLACE TABLE flows(ticker VARCHAR, item VARCHAR, period_end DATE, value DOUBLE, source VARCHAR)")
    con.execute("CREATE OR REPLACE TABLE stocks(ticker VARCHAR, item VARCHAR, date DATE, value DOUBLE, source VARCHAR)")
    con.execute("CREATE OR REPLACE TABLE terms(ticker VARCHAR, section VARCHAR, cash_kind VARCHAR, cash_usd DOUBLE, cost_savings BOOLEAN, status VARCHAR)")
    con.execute("CREATE OR REPLACE TABLE levels(ticker VARCHAR, through DATE, max_level DOUBLE)")
    for t in tickers:
        f = xbrl_dir / f"{t}.json"
        if f.exists():
            flows, stocks = financials.rows(t, financials.load(t, xbrl_dir))
            if flows:
                con.executemany("INSERT INTO flows VALUES (?, ?, ?, ?, ?)", flows)
            if stocks:
                con.executemany("INSERT INTO stocks VALUES (?, ?, ?, ?, ?)", stocks)
        term = terms.get(t)
        if not term:
            continue
        cash = term.get("cash") or {}
        con.execute("INSERT INTO terms VALUES (?, ?, ?, ?, ?, ?)",
                    [t, term.get("section"), cash.get("kind"), cash.get("usd"), term.get("cost_savings_addback"), term.get("status")])
        sched = term.get("schedule") or [{"through": None, "max": term.get("max_at_test")}]
        con.executemany("INSERT INTO levels VALUES (?, ?, ?)", [(t, s.get("through"), s.get("max")) for s in sched])
    con.execute(SQL)
    return con


def latest(con: duckdb.DuckDBPyConnection, quarters: int = 4) -> list[dict]:
    cur = con.execute("SELECT * FROM monitor_trend WHERE recency <= ? ORDER BY ticker, period_end", [quarters])
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def lineage(con: duckdb.DuckDBPyConnection, ticker: str, period_end: str) -> list[dict]:
    """The XBRL facts behind one quarter's row."""
    cur = con.execute("""
        SELECT item, period_end AS date, value, source FROM flows
         WHERE ticker = ? AND period_end BETWEEN CAST(? AS DATE) - INTERVAL 300 DAY AND CAST(? AS DATE)
        UNION ALL
        SELECT item, date, value, source FROM stocks WHERE ticker = ? AND date = CAST(? AS DATE)
        ORDER BY item, date""", [ticker, period_end, period_end, ticker, period_end])
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def dump(rows: list[dict], path: Path) -> None:
    path.write_text(json.dumps(rows, indent=1, default=str), encoding="utf-8")
