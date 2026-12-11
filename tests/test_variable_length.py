"""Variable-length records: change-tag copybooks, COPY REPLACING, OCCURS DEPENDING ON,
RDWs, low-values and Julian dates."""

import csv
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from parity_check.cli import main
from parity_check.compare import FieldRule, classify
from parity_check.copybook import CopybookError, parse_copybook, parse_layout
from parity_check.records import DecodeError, decode_field, encode_layout_record, read_layout

ROOT = Path(__file__).resolve().parents[1]
SCREENING = ROOT / "samples" / "screening"
sys.path.insert(0, str(SCREENING))
import generate_screening  # noqa: E402

# Columns 1-6 hold change tags, a bare tag line, a commented-out old FILLER, and placeholders.
TAGGED = """\
C10001
C10001       :LB:  :P:KEY            PIC  X(04).
C10001       :LB:  :P:CNT            PIC S9(03)  COMP-3.
C10001             88  :P:MAX-CNT        VALUE +5.
C10001       :LB:  :P:TBL
C10001             OCCURS 0 TO 5 TIMES
C10001             DEPENDING ON :P:CNT.
C10001             :LC:  :P:DT       PIC S9(07)  COMP-3.
C10002             :LC:  :P:QTY      PIC  9(01).
C10002*            :LC:  FILLER      PIC  X(01).
"""
REPL = {":P:": "", ":LB:": "05", ":LC:": "10"}


def test_change_tags_and_replacing():
    layout = parse_layout(TAGGED, REPL)
    assert [f.name for f in layout.fields] == ["KEY", "CNT"]
    assert layout.fixed_length == 6
    seg = layout.segments
    assert (seg.counter, seg.min_occurs, seg.max_occurs, seg.segment_length) == ("CNT", 0, 5, 5)
    assert [f.name for f in seg.fields] == ["DT", "QTY"]


def test_missing_replacement_is_named():
    with pytest.raises(CopybookError, match=":LB:"):
        parse_layout(TAGGED, {":P:": ""})


def test_fixed_only_api_refuses_variable_layout():
    with pytest.raises(CopybookError):
        parse_copybook(TAGGED, REPL)


def test_table_must_be_last():
    with pytest.raises(CopybookError):
        parse_layout("01 R. 05 N PIC 9. 05 T OCCURS 0 TO 3 DEPENDING ON N. 10 A PIC X. 05 Z PIC X.")


def _write(tmp_path, records, layout, rdw=False):
    data = b""
    for fixed, segs in records:
        rec = encode_layout_record(fixed, segs, layout)
        data += (len(rec) + 4).to_bytes(2, "big") + b"\0\0" + rec if rdw else rec
    p = tmp_path / "f.dat"
    p.write_bytes(data)
    return str(p)


@pytest.mark.parametrize("rdw", [False, True])
def test_walks_variable_records(tmp_path, rdw):
    layout = parse_layout(TAGGED, REPL)
    recs = [({"KEY": "AAAA"}, [{"DT": 2025063, "QTY": 1}, {"DT": 2024001, "QTY": 2}]),
            ({"KEY": "BBBB"}, []),
            ({"KEY": "CCCC"}, [{"DT": 2026028, "QTY": 3}])]
    rows = [row for _, row in read_layout(_write(tmp_path, recs, layout, rdw), layout, rdw=rdw)]
    assert [(r["KEY"], r["SEG-NO"]) for r in rows] == [("AAAA", 1), ("AAAA", 2), ("BBBB", 0), ("CCCC", 1)]
    assert rows[1]["DT"] == Decimal(2024001) and rows[3]["QTY"] == Decimal(3)
    assert rows[2]["DT"] is None


def test_count_out_of_range_stops_with_position(tmp_path):
    layout = parse_layout(TAGGED, REPL)
    p = tmp_path / "bad.dat"
    p.write_bytes("AAAA".encode("cp037") + bytes.fromhex("009C"))   # count 9 > max 5
    with pytest.raises(DecodeError, match="record 1 at byte 0"):
        list(read_layout(str(p), layout))


def test_truncated_record_is_reported(tmp_path):
    layout = parse_layout(TAGGED, REPL)
    p = tmp_path / "short.dat"
    p.write_bytes("AAAA".encode("cp037") + bytes.fromhex("002C") + b"\x00" * 5)  # says 2 segments, has 1
    with pytest.raises(DecodeError, match="needs 16 bytes"):
        list(read_layout(str(p), layout))


# ---------- low-values ----------

def test_low_values_in_zoned_field_are_not_zero():
    f = parse_copybook("01 R. 05 U PIC 9(01).")[0][0]
    with pytest.raises(DecodeError) as e:
        decode_field(b"\x00", f)
    assert e.value.is_low_values
    assert decode_field(bytes.fromhex("F0"), f) == 0


def test_low_values_classification_and_rule():
    err = DecodeError("U: invalid", b"\x00")
    assert classify(err, "0", FieldRule(type="integer")) == "low_values"
    assert classify(err, "", FieldRule(type="integer", low_values_as="blank")) is None
    assert classify(err, "0", FieldRule(type="integer", low_values_as="blank")) == "null_vs_value"
    assert classify(err, "0", FieldRule(type="integer", low_values_as="zero")) is None
    assert classify("\x00", "", FieldRule()) == "low_values"
    assert classify("\x00", "", FieldRule(low_values_as="blank")) is None


# ---------- Julian dates ----------

JUL = FieldRule(type="date", legacy_format="%Y%j")


@pytest.mark.parametrize("legacy,new,expected", [
    (Decimal(2025063), "2025-03-04", None),
    (Decimal(2025063), "2025-03-05", "value_mismatch"),
    (Decimal(2025063), "2025063", "date_format"),
    (Decimal(2024366), "2024-12-31", None),          # leap year, day 366
])
def test_julian_dates(legacy, new, expected):
    assert classify(legacy, new, JUL) == expected


# ---------- end to end ----------

def test_screening_report_matches_answer_key(tmp_path):
    generate_screening.build(out_dir=tmp_path, beneficiaries=150, seed=99)
    with open(tmp_path / "answer_key.csv") as fh:
        expected = {(r["key"], r["field"], r["category"]) for r in csv.DictReader(fh)}

    args = ["--copybook", str(SCREENING / "screening_aux.cpy"),
            "--legacy", str(tmp_path / "screening_aux.dat"),
            "--new", str(tmp_path / "new_screening.csv"),
            "--rules", str(SCREENING / "rules.json"),
            "--out", str(tmp_path / "report")]
    for k, v in generate_screening.REPLACE.items():
        args += ["--replace", f"{k}={v}"]
    assert main(args) == 1

    out = json.loads((tmp_path / "report.json").read_text())
    found = {(d["key"], d["field"], d["category"]) for d in out["diffs"]}
    found |= {(k, "", "missing_in_new") for k in out["missing_in_new"]}
    found |= {(k, "", "extra_in_new") for k in out["extra_in_new"]}
    assert found - expected == set(), "false positives"
    assert expected - found == set(), "missed defects"
