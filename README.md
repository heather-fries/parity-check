# parity-check

**Prove that a modernized system produces the same results as the legacy mainframe, and when it doesn't, say why.**

Every mainframe replacement has to answer the same question before cutover:
*does the new system give the same answer as the old one, for every record?*
`parity-check` reads the legacy file the way the mainframe does (EBCDIC,
packed decimal, zoned decimal, laid out by a COBOL copybook), including
variable-length records with `OCCURS DEPENDING ON` segment tables. It matches each
record to the new system's output by key, compares every field, and sorts
each difference into a **likely cause**: rounding, sign flip, lost implied
decimal, truncation, date format, missing default and so on.

```
$ parity-check --copybook samples/claims.cpy --legacy samples/legacy_claims.dat \
               --new samples/new_claims.csv --rules samples/rules.json --out samples/parity-report
FAIL: 500 legacy rows, 499 new rows, 475 identical, 3 missing, 2 extra, 22 field differences
  rounding        5
  scale           3
  truncation      3
  case            3
  date_format     2
  value_mismatch  2
  sign_flip       2
  null_vs_value   2
Report: samples/parity-report.md
```

See the full sample report: [`samples/parity-report.md`](samples/parity-report.md).

> All data in this repo is **synthetic**. The copybook is not a CMS layout, and
> the IDs are randomly generated. No real beneficiary, provider or claim
> data is used.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

python samples/generate_samples.py      # build sample files + answer key
parity-check --copybook samples/claims.cpy --legacy samples/legacy_claims.dat \
             --new samples/new_claims.csv --rules samples/rules.json
pytest                                  # 44 tests, including two answer-key checks
parity-view --copybook samples/claims.cpy --file samples/legacy_claims.dat   # see the raw bytes
```

### Variable-length files (OCCURS DEPENDING ON)

`samples/screening/` is a synthetic screening-history aux file in the style
of real mainframe copybooks: change tags in columns 1-6, `COPY REPLACING`
placeholders, a segment table of 0 to 80 occurrences, packed Julian dates,
and low-values in fields that were added to the layout later.

```bash
python samples/screening/generate_screening.py
parity-check --copybook samples/screening/screening_aux.cpy \
             --replace :PFX:=SA- --replace :L1:=05 --replace :L2:=10 --replace :L3:=15 \
             --legacy samples/screening/screening_aux.dat --new samples/screening/new_screening.csv \
             --rules samples/screening/rules.json --out samples/screening/parity-report
```

Each segment becomes one row keyed by the record key plus `SEG-NO`
([ADR 0004](docs/adr/0004-variable-length-records-become-segment-rows.md)).
Add `--rdw` when the file has 4-byte record descriptor words (RECFM=VB).

### Looking inside a file

`parity-view` prints each record field by field, with raw bytes next to the
decoded value, and flags anything that can't be decoded:

```
  SCRN-SVC-DATE      1    4  packed  20 08 21 7C   Decimal('2008217')
  SCRN-UNITS         7    1  zoned   00            !! invalid zoned decimal 00 (low-values)
```

Add `-n 5` for more records, or `--csv readable.csv` to open every row in Excel.

Exit codes: `0` parity, `1` differences found, `2` could not run. This lets
it act as a gate in a CI/CD pipeline.

## How it works

```
claims.cpy ──► copybook parser ──► field layout (offsets, lengths, PIC, COMP-3)
                                         │
legacy_claims.dat (EBCDIC) ──► record decoder ──► legacy records ─┐
                                                                  ├─► match by key ─► compare ─► classify ─► report.md / report.json
new_claims.csv ──────────────────────────────► new records ───────┘          ▲
                                                       rules.json ───────────┘
```

| Module | What it does |
| --- | --- |
| `copybook.py` | Parses PIC X/9, S, V, COMP-3, COMP, OCCURS, OCCURS DEPENDING ON, FILLER, 88-levels, change tags and COPY REPLACING placeholders into byte offsets |
| `records.py` | Decodes EBCDIC (cp037), packed and zoned decimal; walks fixed, ODO and RDW files |
| `view.py` | `parity-view`: shows raw bytes next to decoded values |
| `compare.py` | Matches by key, applies per-field rules, classifies each difference |
| `report.py` | Markdown report for people, JSON for pipelines and dashboards |

**Rules** (`rules.json`) map legacy field names to new column names and set
how each field is compared: type, date formats (including Julian `%Y%j`),
numeric tolerance, trimming, case sensitivity, what low-values should become
(`"low_values_as": "blank"` or `"zero"`), or ignore.

### Difference categories

| Category | Typical root cause |
| --- | --- |
| `scale` | Implied decimal (`V99`) ignored, so 123.45 became 12345 |
| `rounding` | Half-cent rounding rule differs (COBOL `ROUNDED` vs. banker's rounding) |
| `sign_flip` | Sign nibble of a packed field lost, often on adjustments |
| `truncation` | Target column shorter than the legacy field |
| `date_format` | One code path still writes `CCYYMMDD` |
| `null_vs_value` | Blank vs. zero default handled differently |
| `whitespace`, `case` | Padding or case normalization in the new system |
| `low_values` | X'00' where data belongs, often a field carved out of FILLER after old records were written |
| `decode_error` | Bad bytes in the legacy file (for example, spaces in a COMP-3 field) |
| `value_mismatch` | Anything without a known pattern; needs a person to look |

## How it's verified

Each sample generator plants known defects (**27** in the claims sample, **13** in
the screening sample) in the new system's output
and writes them to an `answer_key.csv`. It also adds harmless noise
(trailing spaces, low-values the rules say are fine). Each end-to-end test generates
fresh data with a different seed and requires the tool's findings to
**exactly equal** the answer key: nothing missed, nothing invented. See
[ADR 0002](docs/adr/0002-verify-against-an-independent-answer-key.md).

## Design decisions

- [ADR 0001](docs/adr/0001-classify-differences-not-just-count-them.md): Classify differences, don't just count them
- [ADR 0002](docs/adr/0002-verify-against-an-independent-answer-key.md): Verify against an independent answer key
- [ADR 0003](docs/adr/0003-local-first-cloud-ready.md): Run locally first, built to move to AWS (includes the planned AWS architecture)
- [ADR 0004](docs/adr/0004-variable-length-records-become-segment-rows.md): Variable-length records become one row per segment

## Limitations and roadmap

- [x] `OCCURS DEPENDING ON`, RDWs, change-tag copybooks, Julian dates, low-values
- [ ] `REDEFINES` (rejected with a clear error today)
- [ ] Streaming / sorted-key matching for multi-GB files
- [ ] AWS deployment: S3 → Step Functions → Lambda/Glue → Athena, defined in Terraform
- [ ] Trend view across nightly cycles (is parity improving?)
- [ ] Optional AI summary that drafts a root-cause note per category for the team, checked against the raw examples

## How I built this

<!-- Write this section in your own words. Suggested points:
     - Why: the parity problem you have seen on real modernization work
     - What you designed vs. what AI generated, and how you checked it
     - Something AI got wrong and how a test caught it
-->
