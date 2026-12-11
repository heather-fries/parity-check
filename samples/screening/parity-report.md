# Parity report: FAIL

Legacy: `samples/screening/screening_aux.dat`  
New: `samples/screening/new_screening.csv`  
Run: 2026-12-11 14:14 UTC

## Summary

| Measure | Count | Share of legacy |
| --- | ---: | ---: |
| Legacy rows | 757 | 100% |
| New rows | 756 | 99.9% |
| Matched by key | 755 | 99.7% |
| Matched and identical | 745 | 98.4% |
| Missing from new | 2 | 0.3% |
| Extra in new | 1 | |
| Duplicate keys (legacy / new) | 0 / 0 | |
| Field differences | 10 | |

## Differences by likely cause

| Category | Count | What it usually means |
| --- | ---: | --- |
| null_vs_value | 5 | One side is empty, the other has a value |
| value_mismatch | 3 | Different value, no known pattern |
| date_format | 2 | Same date written in a different format |

## Differences by field

| Field | Total | null_vs_value | date_format | value_mismatch |
| --- | ---: | ---: | ---: | ---: |
| SA-SVC-DATE | 5 |  | 2 | 3 |
| SA-UNITS | 3 | 3 |  |  |
| SA-RISK-IND | 2 | 2 |  |  |

## Examples (up to 5 per field and category)

| Key | Field | Category | Legacy | New |
| --- | --- | --- | --- | --- |
| 3A81V10PD54|G0439|1 | SA-SVC-DATE | date_format | `2006306` | `2006306` |
| 4T10EC8UP26|G0121|6 | SA-SVC-DATE | value_mismatch | `2023018` | `2023-01-19` |
| 3J33MY6TT04|77063|4 | SA-RISK-IND | null_vs_value | `H` | *(blank)* |
| 8YG6W77TE09|G0439|3 | SA-SVC-DATE | date_format | `2024217` | `2024217` |
| 9EA1H53DP60|G0105|1 | SA-SVC-DATE | value_mismatch | `2010190` | `2010-07-10` |
| 2T50TW8UM54|G0121|1 | SA-UNITS | null_vs_value | `X'00'` | `0` |
| 9JC3MP4XJ52|77067|1 | SA-UNITS | null_vs_value | `X'00'` | `0` |
| 4G21MK5QN33|G0105|6 | SA-RISK-IND | null_vs_value | `H` | *(blank)* |
| 1WQ9KH2XV44|82270|1 | SA-SVC-DATE | value_mismatch | `2007162` | `2007-06-12` |
| 2E01GP7JQ07|G0121|3 | SA-UNITS | null_vs_value | `X'00'` | `0` |

## Missing from new

`3C08CT3UA28|G0104|6`, `9F97Q20VF19|77067|2`

## Extra in new

`2NV8E83YY86|Q0091|79`

## Fields with no differences

SA-BENE-ID, SA-HCPCS-CODE, SA-SEG-COUNT, SEG-NO, SA-MOD-TYPE, SA-CLAIM-TYPE, SA-SERV-TYPE, SA-OVERRIDE-IND
