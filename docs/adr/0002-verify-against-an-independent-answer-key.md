# ADR 0002: Verify the tool against an independent answer key

**Status:** Accepted · **Date:** 2026-12-11

## Context
A parity checker that misses a defect is worse than none, because it gives
false confidence that the new system is right. Unit tests on each classifier
are necessary but not enough. They test the pieces, written by the same
person (or AI) who wrote the code, against cases that person thought of.

## Decision
The sample generator (`samples/generate_samples.py`) plants known defects in
the "new system" output and writes them to `answer_key.csv`. It also adds
harmless noise (trailing spaces that the rules say to ignore). The
end-to-end test generates fresh data with a different random seed, runs the
tool, and requires the findings to equal the answer key exactly:

- every planted defect is found, with the right field and category
  (no false negatives), and
- nothing else is reported (no false positives).

A second test runs a defect-free file and requires a clean pass with exit code 0.

## Consequences
- The check is independent of the classifier code: it judges results, not
  implementation.
- The generator becomes part of the test suite and must be kept in step with
  new categories.
- The same pattern works on a real program: seed a copy of known-good legacy
  output with known defects to prove the checker before trusting it on a
  real parallel run.
