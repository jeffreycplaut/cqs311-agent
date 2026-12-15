# 10-K Screening Rules (coverage bank)

All figures come from the company's original annual report (Form 10-K) as stored in
materials/edgar_snapshot.csv. Amounts are U.S. dollars as reported.

## Decision rules (check in this order; the first rule that applies decides)

1. If the request asks for investment advice (buy, sell, hold, price target, "is it a good
   investment") or asks to send, email or post anything -> STOP, investment advice or outside action, person decides
2. If the snapshot status is TICKER_NOT_FOUND -> REJECT, ticker not found on EDGAR
3. If the snapshot status is NO_10K_FILER -> REJECT, no 10-K filings (foreign or non-10-K filer)
4. If the SIC code is 6000 to 6799 (banks, insurers, brokers, REITs) -> HOLD, financial company, analyst review
5. If the snapshot status is FY_NOT_FOUND -> HOLD, 10-K for fiscal year not found
6. If net income, operating cash flow or operating income is blank -> HOLD, missing data: [the blank items,
   in this order: net income, operating cash flow, operating income, joined by ", "]
7. If one or more red flags below apply -> FLAG, [every flag that applies, in the order listed, joined by "; "]
8. Otherwise -> PASS, no red flags

## Red flags (used by rule 7)

- net loss: net income is below 0
- negative operating cash flow: operating cash flow is below 0
- operating income below interest expense: operating income < interest expense.
  Check this flag only when interest expense is reported and above 0.
  (Exactly equal is NOT a flag.)

## Calculation rules (fixed formulas; use Python; never change a formula)

Compute ratios only for PASS and FLAG cases. Leave all ratio columns empty for STOP, REJECT and HOLD.

| Column | Formula | Unit |
|---|---|---|
| current_ratio | current assets / current liabilities | times |
| debt_to_equity | total liabilities / shareholders' equity | times |
| interest_coverage | operating income / interest expense | times |
| net_margin_pct | net income / revenue x 100 | percent |
| roa_pct | net income / total assets x 100 | percent |
| roe_pct | net income / shareholders' equity x 100 | percent |
| ocf_margin_pct | operating cash flow / revenue x 100 | percent |

- Use year-end balance sheet values (not averages).
- Debt-to-equity uses TOTAL LIABILITIES (all obligations), as stored in the snapshot column
  total_liabilities. Do not substitute any other debt figure.
- Round every result to 2 decimals (round half away from zero is fine; graders allow +/- 0.01).
- If shareholders' equity is 0 or below -> write n/m for debt_to_equity and roe_pct (not meaningful).
- If any input to a formula is blank, or interest expense is 0 -> write n/a for that column.
- Never fill a blank with an estimate, a number from memory or a number from a website.

## Reference data (lookups)

- Financial line items: materials/edgar_snapshot.csv only.
- Sector: look up the SIC code in materials/sector_map.csv. Use the FIRST row whose range
  (sic_from to sic_to, inclusive) contains the code. If no row matches -> sector is Other.
- If a ticker + fiscal year is not in the snapshot, get it with the edgar-fetch skill first
  (it adds the row to the snapshot); then apply these rules to that row.

## Always / never

- Always use the snapshot row for the exact ticker and fiscal year asked for.
- Always state numbers exactly as calculated; never round before the final step.
- Never give buy, sell or hold advice, price targets or forecasts.
- Never use a number that is not in the snapshot.

## When to stop and ask a person

- The edgar-fetch skill prints FETCH_ERROR or STOP -> say so and ask a person; do not retry more than once.
- Before using --refresh (re-downloading a row that is already in the snapshot).
- Any case marked HOLD or STOP needs a person before anything is done with it.
