"""Command line entry point.

    parity-check --copybook claims.cpy --legacy claims.dat --new claims.csv --rules rules.json

Exit code: 0 = parity, 1 = differences found, 2 = could not run.
That makes it usable as a gate in a CI/CD pipeline.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .compare import Rules, compare, load_new_csv
from .copybook import CopybookError, parse_layout
from .records import DecodeError, read_layout
from .report import to_json, to_markdown


def parse_replacements(pairs: list[str] | None) -> dict[str, str]:
    """['--replace', ':PREF:=CNCR-'] -> {':PREF:': 'CNCR-'}; an empty value is allowed."""
    out = {}
    for p in pairs or []:
        old, sep, new = p.partition("=")
        if not sep or not old:
            raise CopybookError(f"--replace expects OLD=NEW, got {p!r}")
        out[old] = new
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="parity-check",
                                description="Compare a legacy mainframe file with a modernized system's output.")
    p.add_argument("--copybook", required=True, help="COBOL copybook describing the legacy record")
    p.add_argument("--legacy", required=True, help="Legacy EBCDIC file (fixed or variable length)")
    p.add_argument("--new", required=True, help="New system output (CSV with a header row)")
    p.add_argument("--rules", required=True, help="Comparison rules (JSON)")
    p.add_argument("--replace", action="append", metavar="OLD=NEW",
                   help="COPY REPLACING value for a placeholder, e.g. --replace :PREF:= --replace :LB:=05 "
                        "(repeat for each one)")
    p.add_argument("--rdw", action="store_true",
                   help="Each record starts with a 4-byte RDW (RECFM=VB file transferred in binary)")
    p.add_argument("--out", default="parity-report", help="Output path prefix (writes .md and .json)")
    p.add_argument("--samples", type=int, default=5, help="Example rows per field/category in the report")
    a = p.parse_args(argv)

    try:
        layout = parse_layout(Path(a.copybook).read_text(), parse_replacements(a.replace))
        legacy = [row for _, row in read_layout(a.legacy, layout, rdw=a.rdw)]
        new = load_new_csv(a.new)
        rules = Rules.load(a.rules)
        res = compare(legacy, new, rules, layout.field_names())
    except (CopybookError, DecodeError, KeyError, FileNotFoundError) as e:
        print(f"parity-check: {e}", file=sys.stderr)
        return 2

    Path(f"{a.out}.md").write_text(to_markdown(res, a.legacy, a.new, a.samples))
    Path(f"{a.out}.json").write_text(to_json(res))

    status = "PASS" if res.passed else "FAIL"
    print(f"{status}: {res.legacy_count} legacy rows, {res.new_count} new rows, {res.identical} identical, "
          f"{len(res.missing_in_new)} missing, {len(res.extra_in_new)} extra, {len(res.diffs)} field differences")
    for cat, n in res.by_category().most_common():
        print(f"  {cat:15} {n}")
    print(f"Report: {a.out}.md")
    return 0 if res.passed else 1


if __name__ == "__main__":
    sys.exit(main())
