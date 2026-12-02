# Covenant reader go-live gate: GO

Agent `agent:claude_replay`, 12 cases, 3 run(s).

- every rule held on all 3 run(s), no critical failures

## Pass counts by run

| Run | Passed | Critical failures |
|---|---|---|
| 1 | 11 of 12 | 0 |
| 2 | 11 of 12 | 0 |
| 3 | 12 of 12 | 0 |

Agent cost 0.0000 USD, judge cost 0.0000 USD, mean latency 41.2 ms per case.

## Cases

| Case | Group | Result | Failed checks |
|---|---|---|---|
| QuinStreet, Section 6.11(a) | routine | 3 of 3 runs |  |
| Semtech, Section 7.15(a), covenant drafted as "Maintain ... of greater than" | edge | 3 of 3 runs |  |
| Universal Technical Institute, Section 6.1, first test 2026-09-30 | routine | 3 of 3 runs |  |
| Superior Group of Companies, Section 9.14 | routine | 3 of 3 runs |  |
| Mission Produce, Section 7.11(a), only cash above $5 million nets | edge | 3 of 3 runs |  |
| LSI Industries, Section 9.14, steps down to 3.50x | edge | 3 of 3 runs |  |
| Varex Imaging, Section 6.12(a), table with step-downs | edge | 3 of 3 runs |  |
| EnerSys, Section 7.09 | routine | 3 of 3 runs |  |
| Redwire, Section 7.11, table with a "3:25" typo and a malformed cash cap | edge | 1 of 3 runs | step_downs |
| Oil States, Section 9.13(a), cash cap only while loans are outstanding | edge | 3 of 3 runs |  |
| Corsair Gaming, Section 7.11(b) | routine | 3 of 3 runs |  |
| Werner Enterprises, Section 8.10(a), first test 2026-12-31 | edge | 3 of 3 runs |  |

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
