# ADR 0003: Run locally first, built to move to AWS

**Status:** Accepted · **Date:** 2026-12-11

## Context
Parity checks need to run on a laptop (an analyst investigating one file)
and in a pipeline (every nightly cycle during a parallel run). In a federal
setting, the pipeline version must also keep data inside the approved
environment.

## Decision
The core is plain Python with no third-party dependencies. It is split into
pure functions (parse copybook, decode records, compare, report) with a thin
command line around them. It signals results through exit codes (0 pass,
1 differences, 2 could not run) and writes a machine-readable JSON report
next to the Markdown one.

## Planned AWS deployment (not built yet)
```
legacy file + new output land in S3 (SSE-KMS, private bucket, VPC endpoint)
        │  S3 event / EventBridge rule when both files of a cycle are present
        ▼
Step Functions ──► Lambda: parity-check core (files up to a few GB)
               └─► Glue / ECS task for large files (Lambda: 15 min, 10 GB limits)
        ▼
report.json + report.md written to S3 ──► Athena table for trends across cycles
        ▼
SNS / Slack alert when a cycle fails
```

## Consequences
- No dependencies to approve, scan or patch, which shortens a federal ATO review.
- The same code runs in Lambda or a container unchanged. Only the file
  input and output move to S3.
- Reading the whole file into memory is fine for samples but not for
  multi-GB claim files. The AWS version needs streaming, or matching by
  sorted key, before it is used at production volume.
- Not yet handled: `REDEFINES`. The parser rejects it with a clear error
  instead of silently misreading the record. (`OCCURS DEPENDING ON` was added
  later; see ADR 0004.)
