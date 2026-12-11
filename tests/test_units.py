from decimal import Decimal

import pytest

from parity_check.compare import FieldRule, classify
from parity_check.copybook import CopybookError, parse_copybook
from parity_check.records import CODEPAGE, DecodeError, decode_field, encode_field


# ---------- copybook ----------

def test_layout_offsets_and_lengths():
    fields, length = parse_copybook("""
       01  REC.
           05  ID        PIC X(4).
           05  AMT       PIC S9(7)V99 COMP-3.
           05  QTY       PIC 9(3).
           05  GRP       OCCURS 2 TIMES.
               10  CD    PIC X(2).
           05  FILLER    PIC X(3).
    """)
    by = {f.name: f for f in fields}
    assert [f.name for f in fields] == ["ID", "AMT", "QTY", "CD-1", "CD-2", "FILLER-1"]
    assert (by["AMT"].offset, by["AMT"].length, by["AMT"].scale) == (4, 5, 2)
    assert (by["QTY"].offset, by["CD-1"].offset, by["CD-2"].offset) == (9, 12, 14)
    assert length == 19


def test_sample_copybook_length():
    from pathlib import Path
    _, length = parse_copybook((Path(__file__).parents[1] / "samples" / "claims.cpy").read_text())
    assert length == 111


def test_redefines_is_rejected():
    with pytest.raises(CopybookError):
        parse_copybook("01 R. 05 A PIC X(4). 05 B REDEFINES A PIC 9(4).")


# ---------- packed / zoned decimal ----------

@pytest.mark.parametrize("value", ["0.00", "123.45", "-123.45", "9999999.99", "-0.01"])
def test_packed_round_trip(value):
    f = parse_copybook("01 R. 05 A PIC S9(7)V99 COMP-3.")[0][0]
    assert decode_field(encode_field(Decimal(value), f), f) == Decimal(value)


def test_packed_known_bytes():
    # +12345 in PIC S9(5) COMP-3 is X'12345C' on the mainframe.
    f = parse_copybook("01 R. 05 A PIC S9(5) COMP-3.")[0][0]
    assert encode_field(12345, f) == bytes.fromhex("12345C")
    assert decode_field(bytes.fromhex("12345D"), f) == Decimal(-12345)


def test_zoned_signed():
    f = parse_copybook("01 R. 05 A PIC S9(3)V9.")[0][0]
    # -12.3 is F1 F2 D3 : the sign sits in the zone of the last digit.
    assert decode_field(bytes.fromhex("F0F1F2D3"), f) == Decimal("-12.3")


def test_bad_packed_data_raises():
    f = parse_copybook("01 R. 05 A PIC S9(3) COMP-3.")[0][0]
    with pytest.raises(DecodeError):
        decode_field(" ".encode(CODEPAGE) * 2, f)   # spaces where numbers belong


# ---------- classification ----------

DEC = FieldRule(type="decimal")
STR = FieldRule()
DATE = FieldRule(type="date")


@pytest.mark.parametrize("legacy,new,rule,expected", [
    (Decimal("10.00"), "10.00", DEC, None),
    (Decimal("10.00"), "10.01", DEC, "rounding"),
    (Decimal("-42.10"), "42.10", DEC, "sign_flip"),
    (Decimal("123.45"), "12345.00", DEC, "scale"),
    (Decimal("5"), "", DEC, "null_vs_value"),
    (Decimal("10.00"), "17.25", DEC, "value_mismatch"),
    ("E1190  ", "E1190", STR, None),
    ("E1190  ", "E11", STR, "truncation"),
    ("P", "p", STR, "case"),
    ("P", "p", FieldRule(case_insensitive=True), None),
    (Decimal("20260314"), "2026-03-14", DATE, None),
    (Decimal("20260314"), "20260314", DATE, "date_format"),
    (Decimal("20260314"), "2026-03-15", DATE, "value_mismatch"),
    (Decimal("0"), "", DATE, None),
    (Decimal("0"), "2026-03-15", DATE, "null_vs_value"),
])
def test_classify(legacy, new, rule, expected):
    assert classify(legacy, new, rule) == expected


def test_tolerance_absorbs_small_differences():
    assert classify(Decimal("10.00"), "10.01", FieldRule(type="decimal", tolerance=Decimal("0.01"))) is None
