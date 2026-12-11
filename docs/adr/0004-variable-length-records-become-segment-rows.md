# ADR 0004: Variable-length records become one row per segment

**Status:** Accepted · **Date:** 2026-12-11

## Context
Many mainframe aux files store a key followed by a repeating table whose size
is set by a counter in the record (`OCCURS 0 TO 80 TIMES DEPENDING ON
SEGMT-COUNT`). Records vary in length, and often the file has no RDWs, so the
only way to find where a record ends is to read its counter.

Modernized systems usually store those segments as child rows (or JSON
arrays), not as 80 repeated column groups.

## Decision
- **Reading:** walk the file one record at a time. Read the fixed part, decode
  the counter, check it is within the `OCCURS m TO n` range, then take
  `fixed length + count × segment length` bytes. With `--rdw`, use the 4-byte
  record descriptor word instead. A counter that can't be read or is out of
  range stops the run with the record number and byte offset, because every
  record after it would be misaligned.
- **Comparing:** each segment becomes a row holding the fixed fields plus
  `SEG-NO` (1, 2, ...). A record with zero segments becomes one row with
  `SEG-NO` 0, so it still has to exist in the new system. The comparison key
  is the record key plus `SEG-NO`.
- **Only one table, and only at the end of the record.** That is where COBOL
  requires an OCCURS DEPENDING ON table in practice. Anything else is
  rejected with a clear error.

## Consequences
- A dropped segment shows up as `missing_in_new` with its exact key, rather
  than as a record-level mismatch.
- Matching by `SEG-NO` assumes both systems keep the segments in the same
  order. If the new system sorts them differently (say by date), the key
  should use a natural segment key such as the service date instead.
- Low-values are common in these files because fields get carved out of
  FILLER over time, so old segments never got a value. Numeric fields are
  checked strictly: a byte of X'00' is reported as `low_values`, never read
  as 0. The rule `"low_values_as": "blank"` (or `"zero"`) records what the new
  system is supposed to do with them.
