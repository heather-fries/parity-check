# ADR 0001: Classify differences, don't just count them

**Status:** Accepted · **Date:** 2026-12-11

## Context
During a mainframe replacement, the first parallel run between legacy and new
systems usually produces thousands of field differences. A report that says
"PAID-AMT differs on 1,400 records" doesn't tell the team what to fix, so
analysts end up opening records one at a time.

In practice most differences come from a short list of repeatable causes:
implied decimals (`V99`) dropped, half-cent rounding rules, sign handling on
adjustments, columns too short in the target schema, date formats, and
blanks vs. zero defaults.

## Decision
Every difference is assigned exactly one likely cause from a fixed list
(`decode_error`, `null_vs_value`, `whitespace`, `case`, `truncation`,
`sign_flip`, `scale`, `rounding`, `date_format`, `value_mismatch`). The
checks run in a fixed order, and the first match wins. `value_mismatch` is
the catch-all for anything without a known pattern.

## Consequences
- The report becomes a triage list: "BILLED-AMT: 3 × scale" points straight at
  the parsing of the implied decimal.
- Categories are heuristics. A value that happens to be exactly 100× the
  legacy value is labeled `scale` even if the real cause is something else.
  The report says "likely cause" for this reason, and still shows the raw
  values.
- A new category has to be added in code and covered by a test. That is
  deliberate: categories should reflect real failure modes the team has seen.
