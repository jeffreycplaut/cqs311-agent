---
name: edgar-fetch
description: Use when a screening request names a ticker + fiscal year that is NOT already in materials/edgar_snapshot.csv, or when a person asks to freeze or rebuild the snapshot. Checks the ticker on SEC EDGAR and saves the 10-K line items to the snapshot.
---
# Fetch 10-K data from SEC EDGAR

1. Work from the project folder: /workspaces/cqs311-agent.
2. First look for the ticker + fiscal year in materials/edgar_snapshot.csv. If the row is there, use it and do NOT run the program.
3. Otherwise run (one or more TICKER:YEAR pairs):
   python3 ~/.hermes/skills/edgar-fetch/scripts/edgar_fetch.py TICKER:YEAR
4. Read the printed line. The status column tells you what EDGAR said:
   - OK -> the line items are in the snapshot; apply materials/policy.md
   - TICKER_NOT_FOUND -> the ticker is not on EDGAR's ticker list
   - NO_10K_FILER -> the company does not file 10-Ks (for example a foreign 20-F filer)
   - FY_NOT_FOUND -> no original 10-K for that fiscal year
5. If it prints FETCH_ERROR or STOP, tell the person exactly what it printed and stop. Never guess numbers.
6. Never use --refresh unless a person asks for it.
7. Fiscal year = the year the company itself puts on its 10-K (for example Walmart's fiscal 2024 ends January 2024).

## Example
Request: "Screen KO, fiscal year 2024" and KO:2024 is not in the snapshot
-> run: python3 ~/.hermes/skills/edgar-fetch/scripts/edgar_fetch.py KO:2024
-> output starts with FETCHED and status OK -> apply policy.md to the new snapshot row
