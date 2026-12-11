"""Match legacy and new records by key, compare field by field, and classify every difference.

The classification is the point: "PAID-AMT differs on 14 records" is noise,
"PAID-AMT: 12 rounding, 2 sign flips" tells a team where the bug is.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from .records import DecodeError

# Categories, in the order they are tested. Each is a likely root cause.
CATEGORIES = {
    "low_values":     "Legacy field holds X'00' (low-values) instead of data, often a field added after old records were written",
    "decode_error":   "Legacy value could not be decoded (bad packed/zoned data)",
    "null_vs_value":  "One side is empty, the other has a value",
    "whitespace":     "Equal once padding/whitespace is ignored",
    "case":           "Equal ignoring upper/lower case",
    "truncation":     "New value is a cut-off prefix of the legacy value",
    "sign_flip":      "Same amount, opposite sign",
    "scale":          "Off by a power of 10 (implied decimal point lost)",
    "rounding":       "Numeric difference within one cent (or one unit of the last digit)",
    "date_format":    "Same date written in a different format",
    "value_mismatch": "Different value, no known pattern",
}


@dataclass
class FieldRule:
    type: str = "string"            # string | decimal | integer | date
    new_name: str | None = None     # column name in the new output
    trim: bool = True               # ignore leading/trailing whitespace
    case_insensitive: bool = False
    tolerance: Decimal = Decimal("0")
    legacy_format: str = "%Y%m%d"   # dates
    new_format: str = "%Y-%m-%d"
    ignore: bool = False
    low_values_as: str | None = None  # None = report them; "blank" or "zero" = what the new system should hold


@dataclass
class Rules:
    key: list[str]
    fields: dict[str, FieldRule]
    default: FieldRule = field(default_factory=FieldRule)

    def rule(self, name: str) -> FieldRule:
        return self.fields.get(name, self.default)

    def new_name(self, name: str) -> str:
        return self.rule(name).new_name or name

    @classmethod
    def load(cls, path: str) -> "Rules":
        with open(path) as fh:
            raw = json.load(fh)
        fields = {}
        for name, r in raw.get("fields", {}).items():
            r = dict(r)
            if "tolerance" in r:
                r["tolerance"] = Decimal(str(r["tolerance"]))
            fields[name.upper()] = FieldRule(**r)
        return cls(key=[k.upper() for k in raw["key"]], fields=fields)


@dataclass
class Diff:
    key: str
    field: str
    legacy: str
    new: str
    category: str


@dataclass
class Result:
    legacy_count: int = 0
    new_count: int = 0
    matched: int = 0
    identical: int = 0
    missing_in_new: list[str] = field(default_factory=list)
    extra_in_new: list[str] = field(default_factory=list)
    duplicate_keys: dict[str, list[str]] = field(default_factory=lambda: {"legacy": [], "new": []})
    diffs: list[Diff] = field(default_factory=list)
    fields_compared: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not (self.diffs or self.missing_in_new or self.extra_in_new
                    or self.duplicate_keys["legacy"] or self.duplicate_keys["new"])

    def by_field(self) -> dict[str, Counter]:
        out: dict[str, Counter] = defaultdict(Counter)
        for d in self.diffs:
            out[d.field][d.category] += 1
        return dict(out)

    def by_category(self) -> Counter:
        return Counter(d.category for d in self.diffs)


# ---------- normalising ----------

def _to_decimal(v) -> Decimal | None:
    if v is None:
        return None
    if isinstance(v, Decimal):
        return v
    s = str(v).strip().replace(",", "")
    if s == "":
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _to_date(v, fmt: str):
    s = "" if v is None else str(v).strip()
    if s == "" or s.strip("0") == "":
        return None
    try:
        return datetime.strptime(s, fmt).date()
    except ValueError:
        return None


def _is_low_values(v) -> bool:
    if isinstance(v, DecodeError):
        return v.is_low_values
    return isinstance(v, str) and v != "" and set(v) == {"\x00"}


def _legacy_text(v, rule: FieldRule) -> str:
    if isinstance(v, DecodeError):
        return f"X'{v.raw.hex().upper()}'" if v.raw else str(v)
    if isinstance(v, str) and "\x00" in v:
        return f"X'{v.encode('cp037').hex().upper()}'" if _is_low_values(v) else v.replace("\x00", " ")
    if isinstance(v, Decimal):
        if rule.type == "date":
            # CCYYMMDD is 8 digits; Julian CCYYDDD (%Y%j) is 7.
            return str(int(v)).rjust(7 if "%j" in rule.legacy_format else 8, "0")
        return str(v)
    return "" if v is None else str(v)


# ---------- classifying one pair ----------

def _classify_numeric(a: Decimal | None, b: Decimal | None, rule: FieldRule) -> str | None:
    """Return None if equal (within tolerance), else a category."""
    if a is None and b is None:
        return None
    if a is None or b is None:
        # A zero on one side and blank on the other is a default-value mismatch.
        return "null_vs_value"
    if abs(a - b) <= rule.tolerance:
        return None
    if a != 0 and a == -b:
        return "sign_flip"
    if a != 0 and b != 0:
        for p in (10, 100, 1000):
            if a * p == b or b * p == a:
                return "scale"
    unit = Decimal(1).scaleb(min(a.as_tuple().exponent, b.as_tuple().exponent, -2))
    if abs(a - b) <= unit:
        return "rounding"
    return "value_mismatch"


def _classify_string(a: str, b: str, rule: FieldRule) -> str | None:
    a_cmp, b_cmp = (a.strip(), b.strip()) if rule.trim else (a, b)
    if rule.case_insensitive:
        a_cmp, b_cmp = a_cmp.upper(), b_cmp.upper()
    if a_cmp == b_cmp:
        return None
    if (a_cmp == "") != (b_cmp == ""):
        return "null_vs_value"
    if a.strip() == b.strip():
        return "whitespace"
    if a_cmp.upper() == b_cmp.upper():
        return "case"
    if b_cmp and a_cmp.startswith(b_cmp):
        return "truncation"
    return "value_mismatch"


_OTHER_DATE_FORMATS = ("%Y%m%d", "%m/%d/%Y", "%Y-%m-%d", "%m%d%Y", "%d/%m/%Y", "%Y%j")


def _classify_date(legacy_value, new_value, rule: FieldRule) -> str | None:
    ltxt = _legacy_text(legacy_value, rule).strip()
    ntxt = "" if new_value is None else str(new_value).strip()
    # Mainframes often store "no date" as zeros or spaces.
    l_empty, n_empty = ltxt.strip("0") == "", ntxt == ""
    if l_empty and n_empty:
        return None
    if l_empty != n_empty:
        return "null_vs_value"
    a = _to_date(ltxt, rule.legacy_format)
    b = _to_date(ntxt, rule.new_format)
    if a is not None and a == b:
        return None
    if a is not None and b is None:
        if any(_to_date(ntxt, fmt) == a for fmt in _OTHER_DATE_FORMATS):
            return "date_format"
    return "value_mismatch"


def classify(legacy_value, new_value, rule: FieldRule) -> str | None:
    if _is_low_values(legacy_value):
        if rule.low_values_as is None:
            return "low_values"
        # The rule says what the new system should hold in place of low-values.
        legacy_value = Decimal(0) if rule.low_values_as == "zero" else ""
        if rule.type in ("decimal", "integer") and rule.low_values_as == "blank":
            legacy_value = None
    if isinstance(legacy_value, DecodeError):
        return "decode_error"
    if rule.type in ("decimal", "integer"):
        return _classify_numeric(_to_decimal(legacy_value), _to_decimal(new_value), rule)
    if rule.type == "date":
        return _classify_date(legacy_value, new_value, rule)
    legacy_text = legacy_value if isinstance(legacy_value, str) else _legacy_text(legacy_value, rule)
    return _classify_string(legacy_text, "" if new_value is None else str(new_value), rule)


# ---------- the run ----------

def _key(rec: dict, names: list[str]) -> str:
    return "|".join(str(rec.get(n, "")).strip() for n in names)


def load_new_csv(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def compare(legacy: list[dict], new: list[dict], rules: Rules, legacy_fields: list[str]) -> Result:
    res = Result(legacy_count=len(legacy), new_count=len(new))
    compared = [f for f in legacy_fields if not rules.rule(f).ignore]
    res.fields_compared = compared

    legacy_by_key: dict[str, dict] = {}
    for rec in legacy:
        k = _key(rec, rules.key)
        if k in legacy_by_key:
            res.duplicate_keys["legacy"].append(k)
        legacy_by_key[k] = rec

    new_key_names = [rules.new_name(k) for k in rules.key]
    new_by_key: dict[str, dict] = {}
    for rec in new:
        k = _key(rec, new_key_names)
        if k in new_by_key:
            res.duplicate_keys["new"].append(k)
        new_by_key[k] = rec

    res.missing_in_new = sorted(k for k in legacy_by_key if k not in new_by_key)
    res.extra_in_new = sorted(k for k in new_by_key if k not in legacy_by_key)

    for k, lrec in legacy_by_key.items():
        nrec = new_by_key.get(k)
        if nrec is None:
            continue
        res.matched += 1
        clean = True
        for name in compared:
            rule = rules.rule(name)
            col = rules.new_name(name)
            if col not in nrec:
                raise KeyError(f"new output has no column {col!r} for legacy field {name}")
            cat = classify(lrec.get(name), nrec[col], rule)
            if cat:
                clean = False
                res.diffs.append(Diff(k, name, _legacy_text(lrec.get(name), rule), str(nrec[col]), cat))
        if clean:
            res.identical += 1
    return res
