#!/usr/bin/env python3
"""edgar-fetch: check a ticker on SEC EDGAR and save its 10-K line items to the snapshot.

Run from the project folder (/workspaces/cqs311-agent):
  python3 ~/.hermes/skills/edgar-fetch/scripts/edgar_fetch.py AAPL:2024
  python3 ~/.hermes/skills/edgar-fetch/scripts/edgar_fetch.py AAPL:2024 MSFT:2023 ...
  python3 ~/.hermes/skills/edgar-fetch/scripts/edgar_fetch.py --bank materials/coverage_bank.csv

Rules this program follows:
  * Snapshot first: if materials/edgar_snapshot.csv already has the ticker + fiscal year,
    it prints that row and downloads nothing (so test answers never change).
    Add --refresh to download again on purpose.
  * The ticker list is frozen in materials/company_tickers.json after the first download.
  * Every request sends the SEC-required User-Agent (name + email), read from the
    SEC_USER_AGENT environment variable or from ~/.hermes/.env. Max ~5 requests/second.
  * It never invents a number: a line item it cannot find is left blank and listed.
"""
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date

SNAPSHOT = "materials/edgar_snapshot.csv"
TICKERS_FILE = "materials/company_tickers.json"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"

# Line item -> XBRL us-gaap tags to try, in order. The first tag with a value wins.
TAGS = {
    "revenue": ["Revenues",
                "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractWithCustomerIncludingAssessedTax",
                "SalesRevenueNet"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "operating_income": ["OperatingIncomeLoss"],
    "interest_expense": ["InterestExpense", "InterestExpenseNonoperating",
                         "InterestExpenseDebt", "InterestAndDebtExpense"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities",
                            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "total_assets": ["Assets"],
    "current_assets": ["AssetsCurrent"],
    "current_liabilities": ["LiabilitiesCurrent"],
    "total_liabilities": ["Liabilities"],
    "shareholders_equity": ["StockholdersEquity",
                            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
}
EQUITY_INCL_NCI = ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
                   "StockholdersEquity"]
DURATION_ITEMS = {"revenue", "net_income", "operating_income",
                  "interest_expense", "operating_cash_flow"}

FIELDS = ["ticker", "fiscal_year", "status", "cik", "company_name", "sic", "sic_description",
          "accession", "period_end", "filed",
          "revenue", "net_income", "operating_income", "interest_expense", "operating_cash_flow",
          "total_assets", "current_assets", "current_liabilities", "total_liabilities",
          "shareholders_equity", "liabilities_source", "missing_items", "tags_used", "fetched_on"]


def user_agent():
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        env = os.path.expanduser("~/.hermes/.env")
        if os.path.exists(env):
            with open(env) as f:
                for line in f:
                    if line.startswith("SEC_USER_AGENT="):
                        ua = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not ua or "@" not in ua:
        sys.exit("STOP: SEC_USER_AGENT is not set. A person must add a line like\n"
                 "SEC_USER_AGENT=\"Your Name your.email@binghamton.edu\" to ~/.hermes/.env")
    return ua


_last = [0.0]


def get_json(url):
    wait = 0.2 - (time.time() - _last[0])  # stay well under the SEC limit of 10/second
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": user_agent()})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            _last[0] = time.time()
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        _last[0] = time.time()
        if e.code == 404:
            return None
        raise


def load_snapshot():
    if not os.path.exists(SNAPSHOT):
        return []
    with open(SNAPSHOT, newline="") as f:
        return list(csv.DictReader(f))


def save_snapshot(rows):
    os.makedirs(os.path.dirname(SNAPSHOT), exist_ok=True)
    rows = sorted(rows, key=lambda r: (r["ticker"], r["fiscal_year"]))
    with open(SNAPSHOT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})


def ticker_map():
    if not os.path.exists(TICKERS_FILE):
        data = get_json(TICKERS_URL)
        with open(TICKERS_FILE, "w") as f:
            json.dump(data, f)
    with open(TICKERS_FILE) as f:
        data = json.load(f)
    return {v["ticker"].upper(): (int(v["cik_str"]), v["title"]) for v in data.values()}


def days(start, end):
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def pick_filing(gaap, fy):
    """Return (accession, filed, period_end) of the original 10-K for fiscal year fy."""
    cands = {}
    for concept in gaap.values():
        for unit_facts in concept.get("units", {}).values():
            for x in unit_facts:
                if x.get("form") == "10-K" and x.get("fp") == "FY" and x.get("fy") == fy:
                    cands.setdefault(x["accn"], x.get("filed", ""))
    if not cands:
        return None
    accn = min(cands, key=lambda a: cands[a])  # earliest filed = original, not an amendment
    ends = [x["end"] for x in gaap.get("Assets", {}).get("units", {}).get("USD", [])
            if x.get("accn") == accn]
    if not ends:
        ends = [x["end"] for c in gaap.values() for u in c.get("units", {}).values()
                for x in u if x.get("accn") == accn]
    return accn, cands[accn], max(ends)


def find_value(gaap, tags, accn, period_end, duration):
    for tag in tags:
        for x in gaap.get(tag, {}).get("units", {}).get("USD", []):
            if x.get("accn") != accn or x.get("end") != period_end:
                continue
            if duration:
                if "start" in x and 340 <= days(x["start"], x["end"]) <= 380:
                    return x["val"], tag
            elif "start" not in x:
                return x["val"], tag
    return None, None


def fetch(ticker, fy, tmap, cache):
    row = {"ticker": ticker, "fiscal_year": str(fy), "fetched_on": date.today().isoformat()}
    if ticker not in tmap:
        row["status"] = "TICKER_NOT_FOUND"
        return row
    cik, title = tmap[ticker]
    row.update(cik=str(cik), company_name=title)
    if cik not in cache:
        cache[cik] = (get_json(SUBMISSIONS_URL.format(cik=cik)),
                      get_json(FACTS_URL.format(cik=cik)))
    subs, facts = cache[cik]
    if subs:
        row.update(sic=str(subs.get("sic", "")), sic_description=subs.get("sicDescription", ""))
        forms = set(subs.get("filings", {}).get("recent", {}).get("form", []))
        if "10-K" not in forms:
            row["status"] = "NO_10K_FILER"
            if forms & {"20-F", "40-F"}:
                row["missing_items"] = "files 20-F/40-F (foreign issuer)"
            return row
    gaap = (facts or {}).get("facts", {}).get("us-gaap", {})
    filing = pick_filing(gaap, fy) if gaap else None
    if not filing:
        row["status"] = "FY_NOT_FOUND"
        return row
    accn, filed, period_end = filing
    row.update(status="OK", accession=accn, filed=filed, period_end=period_end)
    used, missing = [], []
    for item, tags in TAGS.items():
        val, tag = find_value(gaap, tags, accn, period_end, item in DURATION_ITEMS)
        if val is None:
            row[item] = ""
            if item != "total_liabilities":
                missing.append(item)
        else:
            row[item] = str(val)
            used.append(f"{item}={tag}")
    if row["total_liabilities"]:
        row["liabilities_source"] = "Liabilities tag"
    else:
        eq, tag = find_value(gaap, EQUITY_INCL_NCI, accn, period_end, False)
        if row["total_assets"] and eq is not None:
            row["total_liabilities"] = str(int(float(row["total_assets"])) - int(eq))
            row["liabilities_source"] = f"computed: Assets - {tag}"
        else:
            missing.append("total_liabilities")
    row["missing_items"] = "; ".join(missing)
    row["tags_used"] = "; ".join(used)
    return row


def main(argv):
    refresh = "--refresh" in argv
    argv = [a for a in argv if a != "--refresh"]
    requests = []
    if argv and argv[0] == "--bank":
        with open(argv[1], newline="") as f:
            requests = [(r["ticker"].strip().upper(), int(r["fiscal_year"])) for r in csv.DictReader(f)]
    else:
        for a in argv:
            t, _, y = a.partition(":")
            if not y.isdigit():
                sys.exit(f"Bad request '{a}'. Use TICKER:YEAR, e.g. AAPL:2024")
            requests.append((t.strip().upper().replace(".", "-"), int(y)))
    if not requests:
        sys.exit(__doc__)
    rows = load_snapshot()
    index = {(r["ticker"], r["fiscal_year"]): r for r in rows}
    tmap, cache, changed = None, {}, False
    for t, y in requests:
        key = (t, str(y))
        if key in index and not refresh:
            print("SNAPSHOT", json.dumps(index[key]))
            continue
        if tmap is None:
            tmap = ticker_map()
        try:
            row = fetch(t, y, tmap, cache)
        except Exception as e:  # network or SEC error: report it, never guess
            print(f"FETCH_ERROR {t}:{y} {e}")
            continue
        index[key] = row
        changed = True
        print("FETCHED", json.dumps(row))
    if changed:
        save_snapshot(list(index.values()))


if __name__ == "__main__":
    main(sys.argv[1:])
