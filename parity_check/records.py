"""Decode (and encode, for test data) mainframe records.

EBCDIC code page 037 is the default for US mainframes.

Fixed-length files are split by record length. Variable-length files are
walked record by record: either each record starts with a 4-byte RDW (record
descriptor word, from a RECFM=VB dataset), or the length comes from the
OCCURS DEPENDING ON counter inside the record itself.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Iterator

from .copybook import Field, Layout

CODEPAGE = "cp037"


class DecodeError(ValueError):
    def __init__(self, message: str, raw: bytes = b""):
        super().__init__(message)
        self.raw = raw

    @property
    def is_low_values(self) -> bool:
        return bool(self.raw) and set(self.raw) == {0x00}


def _describe(raw: bytes) -> str:
    if raw and set(raw) == {0x00}:
        return f"{raw.hex()} (low-values)"
    if raw and set(raw) == {0x40}:
        return f"{raw.hex()} (spaces)"
    if raw and set(raw) == {0xFF}:
        return f"{raw.hex()} (high-values)"
    return raw.hex()


# ---------- decoding ----------

def _unpack_packed(raw: bytes, f: Field) -> Decimal:
    """COMP-3: two digits per byte, last nibble is the sign (C/F = +, D = -)."""
    digits = []
    for b in raw[:-1]:
        digits += [b >> 4, b & 0x0F]
    digits.append(raw[-1] >> 4)
    sign_nibble = raw[-1] & 0x0F
    if any(d > 9 for d in digits) or sign_nibble not in (0xA, 0xB, 0xC, 0xD, 0xE, 0xF):
        raise DecodeError(f"{f.name}: invalid packed decimal {_describe(raw)}", raw)
    value = int("".join(map(str, digits)))
    if sign_nibble in (0xB, 0xD):
        value = -value
    return Decimal(value).scaleb(-f.scale)


def _unzone(raw: bytes, f: Field) -> Decimal:
    """Zoned decimal: one digit per byte (F0-F9); sign lives in the last byte's zone (C/D).

    The zone is checked, not just the digit: X'00' (low-values) has a digit nibble of 0,
    and a lenient reader would quietly turn it into the number 0.
    """
    zones = [b >> 4 for b in raw]
    digits = [b & 0x0F for b in raw]
    if any(d > 9 for d in digits) or any(z != 0xF for z in zones[:-1]) or zones[-1] not in (0xC, 0xD, 0xF):
        raise DecodeError(f"{f.name}: invalid zoned decimal {_describe(raw)}", raw)
    negative = zones[-1] == 0xD
    value = int("".join(map(str, digits)))
    return Decimal(-value if negative else value).scaleb(-f.scale)


def decode_field(raw: bytes, f: Field):
    if f.kind == "alnum":
        return raw.decode(CODEPAGE)
    if f.kind == "packed":
        return _unpack_packed(raw, f)
    if f.kind == "zoned":
        return _unzone(raw, f)
    if f.kind == "binary":
        return Decimal(int.from_bytes(raw, "big", signed=f.signed)).scaleb(-f.scale)
    raise DecodeError(f"unknown field kind {f.kind}")


def _decode_fields(rec: bytes, fields: list[Field], base: int = 0) -> dict:
    """Bad fields don't stop the run: they come back as DecodeError values,
    so the comparison can report them per record."""
    out = {}
    for f in fields:
        if f.is_filler:
            continue
        try:
            out[f.name] = decode_field(rec[base + f.offset:base + f.offset + f.length], f)
        except DecodeError as e:
            out[f.name] = e
    return out


def read_records(path: str, fields: list[Field], record_length: int) -> Iterator[tuple[int, dict]]:
    """Fixed-length file: yield (record_number, {field_name: value})."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) % record_length:
        raise DecodeError(
            f"{path}: size {len(data)} is not a multiple of record length {record_length} "
            "(wrong copybook, or a variable-length file with RDWs?)")
    for n in range(len(data) // record_length):
        yield n + 1, _decode_fields(data[n * record_length:(n + 1) * record_length], fields)


def _split_variable(data: bytes, layout: Layout, rdw: bool, path: str) -> Iterator[tuple[int, int, bytes]]:
    """Yield (record_number, file_offset, record_bytes) for a variable-length file."""
    pos, n = 0, 0
    while pos < len(data):
        n += 1
        if rdw:
            if pos + 4 > len(data):
                raise DecodeError(f"{path}: record {n} at byte {pos}: truncated RDW")
            length = int.from_bytes(data[pos:pos + 2], "big")
            if length < 5 or data[pos + 2:pos + 4] != b"\0\0" or pos + length > len(data):
                raise DecodeError(f"{path}: record {n} at byte {pos}: invalid RDW {data[pos:pos + 4].hex()}")
            yield n, pos, data[pos + 4:pos + length]
            pos += length
            continue
        seg = layout.segments
        counter = next(f for f in layout.fields if f.name == seg.counter)
        raw = data[pos + counter.offset:pos + counter.offset + counter.length]
        if pos + layout.fixed_length > len(data):
            raise DecodeError(f"{path}: record {n} at byte {pos}: file ends inside the fixed part")
        try:
            count = int(decode_field(raw, counter))
        except DecodeError as e:
            raise DecodeError(f"{path}: record {n} at byte {pos}: cannot read {seg.counter}, "
                              f"so the record length is unknown ({e})") from e
        if not seg.min_occurs <= count <= seg.max_occurs:
            raise DecodeError(f"{path}: record {n} at byte {pos}: {seg.counter} = {count}, "
                              f"outside {seg.min_occurs} to {seg.max_occurs}")
        length = layout.fixed_length + count * seg.segment_length
        if pos + length > len(data):
            raise DecodeError(f"{path}: record {n} at byte {pos}: needs {length} bytes, "
                              f"file has {len(data) - pos} left")
        yield n, pos, data[pos:pos + length]
        pos += length


def read_layout(path: str, layout: Layout, rdw: bool = False) -> Iterator[tuple[int, dict]]:
    """Yield (record_number, row) for any layout.

    A record with a segment table becomes one row per segment: the fixed fields
    repeated, plus SEG-NO (1, 2, ...) and that segment's fields. A record with
    zero segments becomes one row with SEG-NO 0 and blank segment fields, so it
    still takes part in the comparison.
    """
    with open(path, "rb") as fh:
        data = fh.read()
    if not layout.is_variable and not rdw:
        yield from read_records(path, layout.fields, layout.fixed_length)
        return
    for n, _pos, rec in _split_variable(data, layout, rdw, path):
        fixed = _decode_fields(rec, layout.fields)
        seg = layout.segments
        if seg is None:
            yield n, fixed
            continue
        count = (len(rec) - layout.fixed_length) // seg.segment_length
        if count == 0:
            yield n, {**fixed, "SEG-NO": 0, **{f.name: None for f in seg.fields if not f.is_filler}}
        for k in range(count):
            base = layout.fixed_length + k * seg.segment_length
            yield n, {**fixed, "SEG-NO": k + 1, **_decode_fields(rec, seg.fields, base)}


# ---------- encoding (used to build synthetic test files) ----------

def encode_field(value, f: Field) -> bytes:
    if isinstance(value, (bytes, bytearray)):      # raw bytes, e.g. b"\x00" to plant low-values
        if len(value) != f.length:
            raise ValueError(f"{f.name}: raw value must be {f.length} bytes")
        return bytes(value)
    if f.kind == "alnum":
        return str(value).ljust(f.length)[:f.length].encode(CODEPAGE)
    n = int((Decimal(value) * (10 ** f.scale)).to_integral_value())
    neg = n < 0
    s = str(abs(n)).rjust(f.digits, "0")
    if len(s) > f.digits:
        raise ValueError(f"{f.name}: {value} does not fit in {f.digits} digits")
    if f.kind == "packed":
        nibbles = [int(c) for c in s]
        if len(nibbles) % 2 == 0:
            nibbles.insert(0, 0)
        nibbles.append(0xD if neg else (0xC if f.signed else 0xF))
        return bytes((nibbles[i] << 4) | nibbles[i + 1] for i in range(0, len(nibbles), 2))
    if f.kind == "zoned":
        out = bytearray(0xF0 | int(c) for c in s)
        if f.signed:
            out[-1] = ((0xD if neg else 0xC) << 4) | (out[-1] & 0x0F)
        return bytes(out)
    if f.kind == "binary":
        return n.to_bytes(f.length, "big", signed=f.signed)
    raise ValueError(f.kind)


def _encode_fields(values: dict, fields: list[Field], length: int, fill: bytes) -> bytearray:
    rec = bytearray(fill * length)
    for f in fields:
        if f.name in values:
            rec[f.offset:f.offset + f.length] = encode_field(values[f.name], f)
    return rec


def encode_record(values: dict, fields: list[Field], record_length: int) -> bytes:
    return bytes(_encode_fields(values, [f for f in fields if not f.is_filler], record_length,
                                " ".encode(CODEPAGE)))


def encode_layout_record(values: dict, segments: list[dict], layout: Layout,
                         filler: bytes = b"\x00") -> bytes:
    """Fixed part + one block per segment. The counter is set from len(segments)."""
    seg = layout.segments
    values = dict(values)
    if seg is not None:
        values[seg.counter] = len(segments)
    rec = _encode_fields(values, layout.fields, layout.fixed_length, filler)
    for s in segments:
        rec += _encode_fields(s, seg.fields, seg.segment_length, filler)
    return bytes(rec)
