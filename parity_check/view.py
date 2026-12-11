"""Show what's inside a mainframe file, field by field: raw bytes next to decoded values.

    parity-view --copybook samples/claims.cpy --file samples/legacy_claims.dat
    parity-view --copybook aux.cpy --file aux.dat --replace :PREF:= --replace :LB:=05 -n 3
    parity-view ... --csv readable.csv        # every row, decoded, for Excel

Values that could not be decoded show as  !! with the reason, e.g. low-values in a numeric field.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from .cli import parse_replacements
from .copybook import CopybookError, Field, parse_layout
from .records import DecodeError, _split_variable, decode_field, read_layout


def _line(f: Field, raw: bytes) -> str:
    hexed = raw.hex(" ").upper()
    hexed = hexed if len(hexed) <= 24 else hexed[:21] + "..."
    if f.is_filler:
        value = ""
    else:
        try:
            value = repr(decode_field(raw, f))
            if f.kind == "alnum" and set(raw) == {0x00}:
                value = "!! low-values (X'00') in a text field"
        except DecodeError as e:
            value = f"!! {str(e).split(': ', 1)[-1]}"
    return f"  {f.name:24} {f.offset:>5} {f.length:>4}  {f.kind:7} {hexed:24} {value}"


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, DecodeError):
        return f"!! X'{v.raw.hex().upper()}'"
    return str(v).replace("\x00", "").rstrip()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="parity-view", description=__doc__.split("\n\n")[0])
    p.add_argument("--copybook", required=True)
    p.add_argument("--file", required=True, help="Mainframe file (EBCDIC, binary transfer)")
    p.add_argument("--replace", action="append", metavar="OLD=NEW", help="COPY REPLACING value, repeatable")
    p.add_argument("--rdw", action="store_true", help="Records start with a 4-byte RDW")
    p.add_argument("-n", "--records", type=int, default=1, help="How many records to show (default 1)")
    p.add_argument("--csv", metavar="PATH", help="Also write every decoded row to this CSV file")
    a = p.parse_args(argv)

    try:
        layout = parse_layout(Path(a.copybook).read_text(), parse_replacements(a.replace))
        data = Path(a.file).read_bytes()
        if layout.is_variable or a.rdw:
            records = list(_split_variable(data, layout, a.rdw, a.file))
        else:
            size = layout.fixed_length
            if len(data) % size:
                raise DecodeError(f"{a.file}: size {len(data)} is not a multiple of record length {size}")
            records = [(i + 1, i * size, data[i * size:(i + 1) * size]) for i in range(len(data) // size)]
    except (CopybookError, DecodeError, FileNotFoundError) as e:
        print(f"parity-view: {e}", file=sys.stderr)
        return 2

    kind = "variable length" if layout.is_variable else f"fixed length {layout.fixed_length}"
    print(f"{a.file}: {len(data)} bytes, {len(records)} records ({kind})\n")
    head = f"  {'Field':24} {'Offset':>5} {'Len':>4}  {'Type':7} {'Raw bytes (hex)':24} Decoded"
    for n, pos, rec in records[:a.records]:
        print(f"--- Record {n} (file byte {pos}, {len(rec)} bytes) ---")
        print(head)
        for f in layout.fields:
            print(_line(f, rec[f.offset:f.offset + f.length]))
        seg = layout.segments
        if seg is not None:
            count = (len(rec) - layout.fixed_length) // seg.segment_length
            for k in range(count):
                base = layout.fixed_length + k * seg.segment_length
                print(f"  -- {seg.name} occurrence {k + 1} of {count} (record byte {base})")
                for f in seg.fields:
                    print(_line(f, rec[base + f.offset:base + f.offset + f.length]))
        print()

    if a.csv:
        names = layout.field_names()
        with open(a.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["RECORD-NO"] + names)
            for n, row in read_layout(a.file, layout, rdw=a.rdw):
                w.writerow([n] + [_cell(row.get(x)) for x in names])
        print(f"Wrote {a.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
