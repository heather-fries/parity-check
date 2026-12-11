# Parity report: FAIL

Legacy: `samples/legacy_claims.dat`  
New: `samples/new_claims.csv`  
Run: 2026-12-11 14:14 UTC

## Summary

| Measure | Count | Share of legacy |
| --- | ---: | ---: |
| Legacy rows | 500 | 100% |
| New rows | 499 | 99.8% |
| Matched by key | 497 | 99.4% |
| Matched and identical | 475 | 95.0% |
| Missing from new | 3 | 0.6% |
| Extra in new | 2 | |
| Duplicate keys (legacy / new) | 0 / 0 | |
| Field differences | 22 | |

## Differences by likely cause

| Category | Count | What it usually means |
| --- | ---: | --- |
| rounding | 5 | Numeric difference within one cent (or one unit of the last digit) |
| scale | 3 | Off by a power of 10 (implied decimal point lost) |
| truncation | 3 | New value is a cut-off prefix of the legacy value |
| case | 3 | Equal ignoring upper/lower case |
| date_format | 2 | Same date written in a different format |
| value_mismatch | 2 | Different value, no known pattern |
| sign_flip | 2 | Same amount, opposite sign |
| null_vs_value | 2 | One side is empty, the other has a value |

## Differences by field

| Field | Total | null_vs_value | case | truncation | sign_flip | scale | rounding | date_format | value_mismatch |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| PAID-AMT | 7 |  |  |  | 2 |  | 5 |  |  |
| BILLED-AMT | 3 |  |  |  |  | 3 |  |  |  |
| DX-CD-1 | 3 |  |  | 3 |  |  |  |  |  |
| CLM-STATUS | 3 |  | 3 |  |  |  |  |  |  |
| FROM-DT | 2 |  |  |  |  |  |  | 2 |  |
| THRU-DT | 2 |  |  |  |  |  |  |  | 2 |
| UNITS | 2 | 2 |  |  |  |  |  |  |  |

## Examples (up to 5 per field and category)

| Key | Field | Category | Legacy | New |
| --- | --- | --- | --- | --- |
| SYN260000000050 | PAID-AMT | rounding | `3862.97` | `3862.98` |
| SYN260000000057 | FROM-DT | date_format | `20260609` | `20260609` |
| SYN260000000069 | PAID-AMT | rounding | `5552.44` | `5552.45` |
| SYN260000000086 | THRU-DT | value_mismatch | `20260121` | `2026-01-22` |
| SYN260000000144 | BILLED-AMT | scale | `7797.58` | `779758.00` |
| SYN260000000161 | PAID-AMT | rounding | `5678.78` | `5678.79` |
| SYN260000000190 | PAID-AMT | sign_flip | `-1716.69` | `1716.69` |
| SYN260000000231 | UNITS | null_vs_value | `10` | *(blank)* |
| SYN260000000244 | PAID-AMT | rounding | `1895.32` | `1895.33` |
| SYN260000000277 | DX-CD-1 | truncation | `Z0000  ` | `Z000` |
| SYN260000000293 | UNITS | null_vs_value | `9` | *(blank)* |
| SYN260000000321 | PAID-AMT | sign_flip | `-2034.81` | `2034.81` |
| SYN260000000324 | FROM-DT | date_format | `20260402` | `20260402` |
| SYN260000000372 | CLM-STATUS | case | `P` | `p` |
| SYN260000000384 | PAID-AMT | rounding | `6605.40` | `6605.41` |
| SYN260000000403 | CLM-STATUS | case | `A` | `a` |
| SYN260000000406 | CLM-STATUS | case | `P` | `p` |
| SYN260000000423 | DX-CD-1 | truncation | `Z0000  ` | `Z000` |
| SYN260000000465 | DX-CD-1 | truncation | `Z0000  ` | `Z000` |
| SYN260000000468 | BILLED-AMT | scale | `1427.50` | `142750.00` |
| SYN260000000486 | THRU-DT | value_mismatch | `20260915` | `2026-09-16` |
| SYN260000000497 | BILLED-AMT | scale | `3717.81` | `371781.00` |

## Missing from new

`SYN260000000012`, `SYN260000000047`, `SYN260000000080`

## Extra in new

`SYN260000900001`, `SYN260000900002`

## Fields with no differences

CLM-ID, MBI, CLM-TYPE, PROVIDER-NPI, HCPCS-CD, DX-CD-2, DX-CD-3, DX-CD-4
