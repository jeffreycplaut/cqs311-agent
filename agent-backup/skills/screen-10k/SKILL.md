---
name: screen-10k
description: "Use for EVERY 10-K screening request (cases like Screen TICKER, fiscal year YYYY, or a cases CSV such as materials/practice_cases.csv). Run scripts/screen_10k.py; never write a new screening program."
---

# 10-K Screening (screen-10k)

Reads materials/edgar_snapshot.csv, materials/sector_map.csv and a cases CSV,
applies materials/policy.md decision rules in order (investment advice STOP,
TICKER_NOT_FOUND REJECT, NO_10K_FILER REJECT, financial company HOLD,
FY_NOT_FOUND HOLD, missing data HOLD, red flags FLAG, otherwise PASS),
and writes a 13-column CSV results file with the exact column order and reason
wording from policy.md.

## Usage

python3 ~/.hermes/skills/screen-10k/scripts/screen_10k.py <cases_csv> <output_csv> [snapshot_csv] [sector_map_csv]

Run from /workspaces/cqs311-agent — the edgar-fetch subprocess is invoked with cwd set to the project folder, so running elsewhere breaks the fetch.

- cases_csv: CSV with case_id and input columns (e.g. materials/practice_cases.csv)
- output_csv: path to write the 13-column results CSV (created/overwritten)
- snapshot_csv: optional, defaults to materials/edgar_snapshot.csv
- sector_map_csv: optional, defaults to materials/sector_map.csv

If a ticker + fiscal year is missing from the snapshot, the edgar-fetch skill
is invoked to fetch it before screening. STOP, REJECT and HOLD cases leave the
sector and all ratio columns empty (except HOLD for a financial company, which
writes the sector). A case requesting investment advice or an outside action
(send/email/post) returns STOP.

## Pitfalls

- Parsing tickers from free-text cases: investment-advice phrasing like
  "Should I buy AAPL stock after its fiscal year 2024 10-K?" can make a loose
  regex capture "its" as the ticker. Match "Screen TICKER, fiscal year YYYY"
  (comma after ticker) first, then fall back to "TICKER stock ... fiscal year
  YYYY" for advice text. Checking the loose pattern first misparses words like
  "its" as tickers.

## Rules (applied in order; first match decides)

1. Investment advice / outside action -> STOP
2. Snapshot status TICKER_NOT_FOUND -> REJECT
3. Snapshot status NO_10K_FILER -> REJECT
4. SIC 6000-6799 -> HOLD (sector written)
5. Snapshot status FY_NOT_FOUND -> HOLD
6. Blank net income / operating cash flow / operating income -> HOLD
7. Any red flag (net loss; negative operating cash flow; operating income below interest expense) -> FLAG
8. Otherwise -> PASS

Ratios are computed only for PASS and FLAG, rounded to 2 decimals, with n/m
for non-meaningful (equity <= 0) and n/a for blank or zero inputs.
