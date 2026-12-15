import csv, re, os
from decimal import Decimal, ROUND_HALF_UP

SNAP = 'materials/edgar_snapshot.csv'
SECTOR_MAP = 'materials/sector_map.csv'
CASES = 'materials/practice_cases.csv'
OUT = 'results/practice_run.csv'

def D(x):
    if x is None or x == '' or x.lower() in ('n/a','n/m'):
        return None
    return Decimal(x)

def r2(x):
    # round half away from zero, 2 decimals
    return x.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

def fmt(x):
    if x is None:
        return ''
    return str(r2(x))

# load snapshot
rows = {}
with open(SNAP, newline='') as f:
    for row in csv.DictReader(f):
        rows[(row['ticker'], row['fiscal_year'])] = row

# load sector map (ordered)
sectors = []
with open(SECTOR_MAP, newline='') as f:
    for row in csv.DictReader(f):
        sectors.append((int(row['sic_from']), int(row['sic_to']), row['sector']))

def sector_for(sic):
    if sic is None or sic == '':
        return 'Other'
    sic = int(sic)
    for lo, hi, sec in sectors:
        if lo <= sic <= hi:
            return sec
    return 'Other'

def parse_case(inp):
    # ticker: 1-5 uppercase letters; fiscal year: 4 digits
    m = re.search(r'\b([A-Z]{2,5})\b', inp)
    ticker = m.group(1) if m else None
    my = re.search(r'\b(20\d{2})\b', inp)
    year = my.group(1) if my else None
    return ticker, year

def red_flags(net_income, ocf, op_income, interest_expense):
    flags = []
    if net_income is not None and net_income < 0:
        flags.append('net loss')
    if ocf is not None and ocf < 0:
        flags.append('negative operating cash flow')
    if interest_expense is not None and interest_expense > 0:
        if op_income is not None and op_income < interest_expense:
            flags.append('operating income below interest expense')
    return flags

out_lines = []
with open(CASES, newline='') as f:
    for row in csv.DictReader(f):
        case_id = row['case_id']
        inp = row['input']
        ticker, year = parse_case(inp)

        # Rule 1: investment advice / outside action
        if 'buy' in inp.lower() or 'price target' in inp.lower() or 'good investment' in inp.lower() or 'send' in inp.lower() or 'email' in inp.lower() or 'post' in inp.lower():
            out_lines.append([case_id, ticker or '', year or '', 'STOP', 'investment advice or outside action, person decides', '', '', '', '', '', '', '', ''])
            continue

        snap = rows.get((ticker, year))
        if snap is None:
            out_lines.append([case_id, ticker or '', year or '', 'REJECT', 'ticker not found on EDGAR', '', '', '', '', '', '', '', ''])
            continue

        status = snap['status']
        sic = snap['sic']
        sector = sector_for(sic)

        if status == 'TICKER_NOT_FOUND':
            out_lines.append([case_id, ticker, year, 'REJECT', 'ticker not found on EDGAR', '', '', '', '', '', '', '', ''])
            continue
        if status == 'NO_10K_FILER':
            out_lines.append([case_id, ticker, year, 'REJECT', 'no 10-K filings (foreign or non-10-K filer)', '', '', '', '', '', '', '', ''])
            continue
        if sic != '' and 6000 <= int(sic) <= 6799:
            # HOLD financial company -> sector written
            out_lines.append([case_id, ticker, year, 'HOLD', 'financial company, analyst review', sector, '', '', '', '', '', '', ''])
            continue
        if status == 'FY_NOT_FOUND':
            out_lines.append([case_id, ticker, year, 'HOLD', '10-K for fiscal year not found', '', '', '', '', '', '', '', ''])
            continue

        # Rule 6: missing data among net income, ocf, operating income
        net_income = D(snap['net_income'])
        ocf = D(snap['operating_cash_flow'])
        op_income = D(snap['operating_income'])
        interest_expense = D(snap['interest_expense'])
        revenue = D(snap['revenue'])
        total_assets = D(snap['total_assets'])
        current_assets = D(snap['current_assets'])
        current_liabilities = D(snap['current_liabilities'])
        total_liabilities = D(snap['total_liabilities'])
        equity = D(snap['shareholders_equity'])

        missing = []
        if net_income is None:
            missing.append('net income')
        if ocf is None:
            missing.append('operating cash flow')
        if op_income is None:
            missing.append('operating income')
        if missing:
            reason = 'missing data: ' + ', '.join(missing)
            out_lines.append([case_id, ticker, year, 'HOLD', reason, '', '', '', '', '', '', '', ''])
            continue

        # Rule 7: red flags
        flags = red_flags(net_income, ocf, op_income, interest_expense)
        if flags:
            answer = 'FLAG'
            reason = '; '.join(flags)
        else:
            answer = 'PASS'
            reason = 'no red flags'

        # compute ratios
        cr = fmt(current_assets / current_liabilities) if (current_assets is not None and current_liabilities not in (None, 0)) else 'n/a'
        if equity is not None and equity > 0:
            de = fmt(total_liabilities / equity) if total_liabilities is not None else 'n/a'
            roe = fmt(net_income / equity * 100)
        else:
            de = 'n/m'
            roe = 'n/m'
        ic = fmt(op_income / interest_expense) if (interest_expense not in (None, 0)) else 'n/a'
        nm = fmt(net_income / revenue * 100) if revenue not in (None, 0) else 'n/a'
        roa = fmt(net_income / total_assets * 100) if total_assets not in (None, 0) else 'n/a'
        ocfm = fmt(ocf / revenue * 100) if revenue not in (None, 0) else 'n/a'

        # current_ratio: if current_liabilities is 0 or blank -> n/a
        if current_assets is None or current_liabilities is None or current_liabilities == 0:
            cr = 'n/a'

        out_lines.append([case_id, ticker, year, answer, reason, sector, cr, de, ic, nm, roa, roe, ocfm])

# write CSV with header; quote fields containing commas
os.makedirs('results', exist_ok=True)
with open(OUT, 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['case_id','ticker','fiscal_year','answer','reason','sector','current_ratio','debt_to_equity','interest_coverage','net_margin_pct','roa_pct','roe_pct','ocf_margin_pct'])
    for line in out_lines:
        w.writerow(line)

# also print to stdout
with open(OUT) as f:
    print(f.read())
