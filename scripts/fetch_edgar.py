"""Download each borrower's credit agreement and XBRL company facts from SEC EDGAR.

SEC asks automated clients to identify themselves; set SEC_USER_AGENT to a name and contact.
Run in CI by .github/workflows/fetch.yml, which commits data/agreements and data/xbrl.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from monitor.financials import FLOW_TAGS, STOCK_TAGS  # noqa: E402
from monitor.text import html_to_text  # noqa: E402

UA = os.environ.get("SEC_USER_AGENT", "covenant-headroom-monitor github.com/pg2342-hub/covenant-headroom-monitor")
KEEP = {t for tags in [*FLOW_TAGS.values(), *STOCK_TAGS.values()] for t in tags}
# Keep every tag that could feed EBITDA or net debt, so a new mapping never needs a refetch. Facts from 2022 on.
KEEP_RE = re.compile(r"Depreciation|Amortization|Impairment|OperatingIncome|IncomeLossFromContinuingOperationsBefore|InterestExpense|Debt|LineOfCredit|Cash|ShareBased|Restructuring|Borrowings")
SINCE = "2022-01-01"


def _slim(tag: dict) -> dict:
    usd = [r for r in tag.get("units", {}).get("USD", []) if r.get("end", "") >= SINCE]
    return {"units": {"USD": usd}} if usd else {}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if attempt == 3:
                raise
            print(f"retry {url}: {e}")
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def main() -> None:
    borrowers = yaml.safe_load((ROOT / "borrowers.yml").read_text())["borrowers"]
    (ROOT / "data" / "agreements").mkdir(parents=True, exist_ok=True)
    (ROOT / "data" / "xbrl").mkdir(parents=True, exist_ok=True)
    manifest = []
    for b in borrowers:
        acc = b["accession"].replace("-", "")
        url = f"https://www.sec.gov/Archives/edgar/data/{b['cik']}/{acc}/{b['file']}"
        text = html_to_text(get(url).decode("utf-8", errors="replace"))
        (ROOT / "data" / "agreements" / f"{b['ticker']}.txt").write_text(text, encoding="utf-8")
        time.sleep(0.3)
        facts_url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(b['cik']):010d}.json"
        cf = json.loads(get(facts_url))
        slim = {"cik": cf.get("cik"), "entityName": cf.get("entityName"),
                "facts": {"us-gaap": {k: sv for k, v in cf.get("facts", {}).get("us-gaap", {}).items()
                                      if (k in KEEP or KEEP_RE.search(k)) and (sv := _slim(v))}}}
        (ROOT / "data" / "xbrl" / f"{b['ticker']}.json").write_text(json.dumps(slim), encoding="utf-8")
        manifest.append({"ticker": b["ticker"], "agreement_url": url, "agreement_chars": len(text), "xbrl_url": facts_url,
                         "xbrl_tags": sorted(slim["facts"]["us-gaap"])})
        print(b["ticker"], len(text), "chars,", len(slim["facts"]["us-gaap"]), "xbrl tags")
        time.sleep(0.3)
    (ROOT / "data" / "sources.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
