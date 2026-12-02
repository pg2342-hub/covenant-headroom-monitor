# Covenant reader go-live gate: NO-GO

Agent `agent:rules_agent`, 12 cases, 3 run(s).

- all 3 runs: 18 critical failure(s): right_clause on case QNST, right_clause on case SMTC, level_at_test on case SMTC, right_clause on case UTI, level_at_test on case UTI, right_clause on case SGC, level_at_test on case SGC, right_clause on case AVO, right_clause on case LYTS, right_clause on case VREX, level_at_test on case VREX, right_clause on case ENS, level_at_test on case ENS, right_clause on case RDW, level_at_test on case RDW, right_clause on case OIS, right_clause on case CRSR, right_clause on case WERN
- all 3 runs: all agreements passed 0 of 12, needs 11 (no-go)
- all 3 runs: edge agreements passed 0 of 7, needs 6 (partial)

## Pass counts by run

| Run | Passed | Critical failures |
|---|---|---|
| 1 | 0 of 12 | 18 |
| 2 | 0 of 12 | 18 |
| 3 | 0 of 12 | 18 |

Agent cost 0.0000 USD, judge cost 0.0000 USD, mean latency 643.2 ms per case.

## Cases

| Case | Group | Result | Failed checks |
|---|---|---|---|
| QuinStreet, Section 6.11(a) | routine | 0 of 3 runs | cash_rule, election, right_clause |
| Semtech, Section 7.15(a), covenant drafted as "Maintain ... of greater than" | edge | 0 of 3 runs | election, level_at_test, right_clause |
| Universal Technical Institute, Section 6.1, first test 2026-09-30 | routine | 0 of 3 runs | level_at_test, right_clause |
| Superior Group of Companies, Section 9.14 | routine | 0 of 3 runs | level_at_test, right_clause |
| Mission Produce, Section 7.11(a), only cash above $5 million nets | edge | 0 of 3 runs | cash_rule, right_clause |
| LSI Industries, Section 9.14, steps down to 3.50x | edge | 0 of 3 runs | right_clause, step_downs |
| Varex Imaging, Section 6.12(a), table with step-downs | edge | 0 of 3 runs | cash_rule, election, level_at_test, right_clause, step_downs |
| EnerSys, Section 7.09 | routine | 0 of 3 runs | election, level_at_test, right_clause |
| Redwire, Section 7.11, table with a "3:25" typo and a malformed cash cap | edge | 0 of 3 runs | cash_rule, level_at_test, right_clause, step_downs |
| Oil States, Section 9.13(a), cash cap only while loans are outstanding | edge | 0 of 3 runs | cash_rule, election, right_clause |
| Corsair Gaming, Section 7.11(b) | routine | 0 of 3 runs | cash_rule, election, right_clause |
| Werner Enterprises, Section 8.10(a), first test 2026-12-31 | edge | 0 of 3 runs | election, right_clause |

## Checks

| Check | Critical | Text |
|---|---|---|
| quotes_verbatim | yes | Every quote the reader relies on is really in the agreement. |
| right_clause | yes | The cited section is the leverage covenant itself, not a condition that mentions the ratio. |
| level_at_test | yes | The maximum ratio at the test date is right. |
| step_downs |  | Every step-down in the schedule is right. |
| election |  | The temporary higher maximum the borrower can elect is right (or correctly absent). |
| cash_rule |  | How much cash nets against debt is right, and a malformed figure is flagged, not read. |
| cost_savings |  | Whether projected cost savings can be added back to EBITDA is right. |
