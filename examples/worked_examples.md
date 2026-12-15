# Worked examples (correct output)

These four companies are FICTIONAL (tickers starting with EX are not in the snapshot). They show
how materials/policy.md turns one snapshot row into one output line. Amounts are U.S. dollars.

Input: E01, "Screen EXMF, fiscal year 2024". Snapshot row: status OK, SIC 3530, revenue 50,000,000;
net income 4,000,000; operating income 6,500,000; interest expense 500,000; operating cash flow 7,200,000;
total assets 40,000,000; current assets 15,000,000; current liabilities 10,000,000;
total liabilities 24,000,000; shareholders' equity 16,000,000
Output: E01,EXMF,2024,PASS,no red flags,Industrials,1.50,1.50,13.00,8.00,10.00,25.00,14.40

Input: E02, "Screen EXAV, fiscal year 2024". Snapshot row: status OK, SIC 3721, revenue 20,000,000;
net income -3,000,000; operating income -1,000,000; interest expense 900,000; operating cash flow -500,000;
total assets 30,000,000; current assets 9,000,000; current liabilities 12,000,000;
total liabilities 32,000,000; shareholders' equity -2,000,000
Output: E02,EXAV,2024,FLAG,net loss; negative operating cash flow; operating income below interest expense,Industrials,0.75,n/m,-1.11,-15.00,-10.00,n/m,-2.50
(Why: all three red flags apply, listed in policy order. Equity is below 0, so debt-to-equity and ROE are n/m.)

Input: E03, "Screen EXSW, fiscal year 2024". Snapshot row: status OK, SIC 7372, revenue 10,000,000;
net income 1,234,567; operating income 1,500,000; interest expense blank; operating cash flow 2,000,000;
total assets 12,000,000; current assets 6,000,000; current liabilities 3,000,000;
total liabilities 5,000,000; shareholders' equity 7,000,000
Output: E03,EXSW,2024,PASS,no red flags,Technology,2.00,0.71,n/a,12.35,10.29,17.64,20.00
(Why: interest expense is blank, so interest coverage is n/a and the interest flag is not checked.
Interest expense is not one of the items that forces a HOLD.)

Input: E04, "Screen EXBK, fiscal year 2024". Snapshot row: status OK, SIC 6022 (state commercial bank)
Output: E04,EXBK,2024,HOLD,"financial company, analyst review",Financials,,,,,,,
(Why: rule 4 comes before any calculation. Banks do not report current assets, so the ratios do not fit.)
