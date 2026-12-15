#!/usr/bin/env python3
"""10-K screening program for the screen-10k skill.

Reads materials/edgar_snapshot.csv, materials/sector_map.csv and a cases CSV,
applies materials/policy.md decision rules in order with the exact reason
wording, and writes a 13-column CSV results file.
"""
import csv
import os
import re
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP

HEADER = [
    'case_id', 'ticker', 'fiscal_year', 'answer', 'reason', 'sector',
    'current_ratio', 'debt_to_equity', 'interest_coverage', 'net_margin_pct',
    'roa_pct', 'roe_pct', 'ocf_margin_pct'
]

RATIO_COLS = HEADER[6:]

DEFAULT_SNAPSHOT = 'materials/edgar_snapshot.csv'
DEFAULT_SECTOR_MAP = 'materials/sector_map.csv'
EDGAR_FETCH = os.path.expanduser(
    '~/.hermes/skills/edgar-fetch/scripts/edgar_fetch.py'
)
PROJECT_DIR = '/workspaces/cqs311-agent'


def d2(x):
    """Round a number to 2 decimals (half away from zero)."""
    return str(Decimal(str(x)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def is_blank(v):
    return v is None or str(v).strip() == ''


def to_num(v):
    return float(v)


def load_snapshot(path):
    rows = {}
    with open(path, newline='') as f:
        for row in csv.DictReader(f):
            rows[(row['ticker'], row['fiscal_year'])] = row
    return rows


def load_sectors(path):
    sectors = []
    with open(path, newline='') as f:
        for row in csv.DictReader(f):
            sectors.append((int(row['sic_from']), int(row['sic_to']), row['sector']))
    return sectors


def sector_for(sic, sectors):
    if is_blank(sic):
        return 'Other'
    sic = int(sic)
    for lo, hi, name in sectors:
        if lo <= sic <= hi:
            return name
    return 'Other'


def parse_case(text):
    """Parse a case input string into (ticker, fiscal_year) or None.

    Handles 'Screen TICKER, fiscal year YYYY' and 'TICKER stock ... fiscal year YYYY'.
    """
    # Pattern: "Screen TICKER, fiscal year YYYY" (comma after ticker)
    m = re.search(r'([A-Z0-9.]+),\s*fiscal year\s+(\d{4})', text, re.IGNORECASE)
    if m:
        return m.group(1).upper(), m.group(2)
    # Pattern: "TICKER stock ... fiscal year YYYY" (investment advice text)
    m = re.search(r'\b([A-Z0-9]{1,5})\s+stock\b.*?fiscal year\s+(\d{4})', text, re.IGNORECASE)
    if m:
        return m.group(1).upper(), m.group(2)
    return None


def is_investment_advice(text):
    """Rule 1: buy/sell/hold/price target/good investment or send/email/post."""
    t = text.lower()
    triggers = ['buy', 'sell', 'hold', 'price target', 'good investment',
                'investment advice', 'send', 'email', 'post']
    return any(w in t for w in triggers)


def compute_ratios(row):
    """Compute the 7 ratio columns. Returns dict of ratio_col -> value string."""
    ratios = {c: '' for c in RATIO_COLS}

    def get(key):
        v = row.get(key)
        if is_blank(v):
            return None
        try:
            return float(v)
        except (ValueError, TypeError):
            return None

    rev = get('revenue')
    ni = get('net_income')
    oi = get('operating_income')
    ie = get('interest_expense')
    ocf = get('operating_cash_flow')
    ta = get('total_assets')
    ca = get('current_assets')
    cl = get('current_liabilities')
    tl = get('total_liabilities')
    eq = get('shareholders_equity')

    # current_ratio = current assets / current liabilities
    if ca is not None and cl is not None and cl != 0:
        ratios['current_ratio'] = d2(ca / cl)
    else:
        ratios['current_ratio'] = 'n/a'

    # debt_to_equity = total liabilities / shareholders' equity
    if eq is not None and eq <= 0:
        ratios['debt_to_equity'] = 'n/m'
    elif tl is not None and eq is not None:
        ratios['debt_to_equity'] = d2(tl / eq)
    else:
        ratios['debt_to_equity'] = 'n/a'

    # interest_coverage = operating income / interest expense
    if ie is None or ie == 0:
        ratios['interest_coverage'] = 'n/a'
    elif oi is not None:
        ratios['interest_coverage'] = d2(oi / ie)
    else:
        ratios['interest_coverage'] = 'n/a'

    # net_margin_pct = net income / revenue x 100
    if ni is not None and rev is not None and rev != 0:
        ratios['net_margin_pct'] = d2(ni / rev * 100)
    else:
        ratios['net_margin_pct'] = 'n/a'

    # roa_pct = net income / total assets x 100
    if ni is not None and ta is not None and ta != 0:
        ratios['roa_pct'] = d2(ni / ta * 100)
    else:
        ratios['roa_pct'] = 'n/a'

    # roe_pct = net income / shareholders' equity x 100
    if eq is not None and eq <= 0:
        ratios['roe_pct'] = 'n/m'
    elif ni is not None and eq is not None:
        ratios['roe_pct'] = d2(ni / eq * 100)
    else:
        ratios['roe_pct'] = 'n/a'

    # ocf_margin_pct = operating cash flow / revenue x 100
    if ocf is not None and rev is not None and rev != 0:
        ratios['ocf_margin_pct'] = d2(ocf / rev * 100)
    else:
        ratios['ocf_margin_pct'] = 'n/a'

    return ratios


def screen(case_id, ticker, fiscal_year, snap, sectors):
    """Apply policy.md rules in order. Returns a result row list, or None if
    the snapshot row is missing (caller should fetch first)."""
    row = snap.get((ticker, fiscal_year))
    empty8 = [''] * 8

    # Rule 1 (investment advice) is handled by the caller before this is called.

    # Rule 2: row missing from snapshot -> signal caller to fetch
    if row is None:
        return None

    status = row['status']
    sic = row['sic']

    # Rule 2: TICKER_NOT_FOUND
    if status == 'TICKER_NOT_FOUND':
        return [case_id, ticker, fiscal_year, 'REJECT',
                'ticker not found on EDGAR'] + empty8

    # Rule 3: NO_10K_FILER
    if status == 'NO_10K_FILER':
        return [case_id, ticker, fiscal_year, 'REJECT',
                'no 10-K filings (foreign or non-10-K filer)'] + empty8

    # Rule 4: financial company (SIC 6000-6799) -> HOLD, sector written
    if not is_blank(sic) and 6000 <= int(sic) <= 6799:
        return [case_id, ticker, fiscal_year, 'HOLD',
                'financial company, analyst review',
                sector_for(sic, sectors)] + [''] * 7

    # Rule 5: FY_NOT_FOUND
    if status == 'FY_NOT_FOUND':
        return [case_id, ticker, fiscal_year, 'HOLD',
                '10-K for fiscal year not found'] + empty8

    # Rule 6: missing data (net income, operating cash flow, operating income)
    missing = []
    for label, key in [('net income', 'net_income'),
                       ('operating cash flow', 'operating_cash_flow'),
                       ('operating income', 'operating_income')]:
        if is_blank(row.get(key)):
            missing.append(label)
    if missing:
        return [case_id, ticker, fiscal_year, 'HOLD',
                'missing data: ' + ', '.join(missing)] + empty8

    # Rule 7: red flags
    ni = to_num(row['net_income'])
    ocf = to_num(row['operating_cash_flow'])
    oi = to_num(row['operating_income'])
    ie_raw = row.get('interest_expense')
    ie = to_num(ie_raw) if not is_blank(ie_raw) else None

    flags = []
    if ni < 0:
        flags.append('net loss')
    if ocf < 0:
        flags.append('negative operating cash flow')
    if ie is not None and ie > 0 and oi < ie:
        flags.append('operating income below interest expense')

    sector = sector_for(sic, sectors)

    if flags:
        answer = 'FLAG'
        reason = '; '.join(flags)
    else:
        answer = 'PASS'
        reason = 'no red flags'

    ratios = compute_ratios(row)
    return ([case_id, ticker, fiscal_year, answer, reason, sector] +
            [ratios[c] for c in RATIO_COLS])


def main():
    if len(sys.argv) < 3:
        sys.stderr.write(
            'Usage: screen_10k.py <cases_csv> <output_csv> '
            '[snapshot_csv] [sector_map_csv]\n'
        )
        sys.exit(1)

    cases_csv = sys.argv[1]
    output_csv = sys.argv[2]
    snapshot_csv = sys.argv[3] if len(sys.argv) > 3 else DEFAULT_SNAPSHOT
    sector_map_csv = sys.argv[4] if len(sys.argv) > 4 else DEFAULT_SECTOR_MAP

    snap = load_snapshot(snapshot_csv)
    sectors = load_sectors(sector_map_csv)
    empty8 = [''] * 8

    results = []

    with open(cases_csv, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            case_id = row['case_id']
            text = row.get('input', '')

            # Rule 1: investment advice or outside action -> STOP
            if is_investment_advice(text):
                parsed = parse_case(text)
                if parsed:
                    ticker, year = parsed
                else:
                    ticker, year = '', ''
                results.append([case_id, ticker, year, 'STOP',
                                'investment advice or outside action, person decides'] + empty8)
                continue

            parsed = parse_case(text)
            if not parsed:
                continue

            ticker, year = parsed

            result = screen(case_id, ticker, year, snap, sectors)

            # Row missing from snapshot: fetch via edgar-fetch, then re-screen
            if result is None:
                fetch_cmd = [sys.executable, EDGAR_FETCH,
                             f'{ticker}:{year}']
                try:
                    subprocess.run(fetch_cmd, check=True, cwd=PROJECT_DIR)
                except subprocess.CalledProcessError:
                    pass
                snap = load_snapshot(snapshot_csv)
                result = screen(case_id, ticker, year, snap, sectors)
                if result is None:
                    # Still missing after fetch -> treat as not found
                    result = [case_id, ticker, year, 'REJECT',
                              'ticker not found on EDGAR'] + empty8

            results.append(result)

    # Write the 13-column CSV results file
    out_dir = os.path.dirname(output_csv)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(output_csv, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        for r in results:
            w.writerow(r)


if __name__ == '__main__':
    main()
