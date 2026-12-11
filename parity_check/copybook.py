"""Parse a COBOL copybook into a record layout.

Supports what most mainframe record layouts use:
  - PIC X(n), PIC 9(n), signed (S), implied decimal (V)
  - USAGE DISPLAY (default), COMP-3 (packed decimal), COMP / BINARY
  - OCCURS n TIMES on groups and elementary items (flattened as NAME-1, NAME-2, ...)
  - OCCURS m TO n TIMES DEPENDING ON counter, as the last item of the record
    (the variable-length "segment table" pattern)
  - FILLER (kept for offsets, hidden from comparison)
  - 88-level condition names, including multi-line VALUE ... THRU lists (ignored)
  - Fixed-format source: change tags or sequence numbers in columns 1-6,
    comment lines (* or / in column 7), columns 73-80 ignored
  - COPY ... REPLACING placeholders such as :PREF: and :LB:, via `replacements`

Not supported (raises CopybookError): REDEFINES, more than one OCCURS DEPENDING ON,
OCCURS DEPENDING ON that is not the last item in the record.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace


class CopybookError(ValueError):
    pass


@dataclass(frozen=True)
class Field:
    name: str
    offset: int          # byte offset within the record (or within one segment)
    length: int          # length in bytes
    kind: str            # "alnum" | "zoned" | "packed" | "binary"
    digits: int = 0      # total digits for numeric fields
    scale: int = 0       # digits after the implied decimal point
    signed: bool = False

    @property
    def is_filler(self) -> bool:
        return self.name.startswith("FILLER")


@dataclass
class SegmentTable:
    """An OCCURS ... DEPENDING ON table at the end of the record."""
    name: str
    counter: str                 # name of the field holding the occurrence count
    min_occurs: int
    max_occurs: int
    fields: list[Field]          # offsets relative to the start of one segment
    segment_length: int


@dataclass
class Layout:
    fields: list[Field]          # the fixed part of the record
    fixed_length: int
    segments: SegmentTable | None = None

    @property
    def is_variable(self) -> bool:
        return self.segments is not None

    @property
    def max_length(self) -> int:
        if self.segments is None:
            return self.fixed_length
        return self.fixed_length + self.segments.max_occurs * self.segments.segment_length

    def field_names(self) -> list[str]:
        """Names a decoded row carries, in order (fillers left out)."""
        names = [f.name for f in self.fields if not f.is_filler]
        if self.segments is not None:
            names += ["SEG-NO"] + [f.name for f in self.segments.fields if not f.is_filler]
        return names


@dataclass
class _Node:
    level: int
    name: str
    pic: str | None
    usage: str
    occurs: int
    children: list["_Node"] = field(default_factory=list)
    depending_on: str | None = None
    min_occurs: int = 0


_PIC_RE = re.compile(r"PIC(?:TURE)?\s+(?:IS\s+)?(\S+)", re.I)
_OCCURS_RE = re.compile(r"OCCURS\s+(\d+)(?:\s+TO\s+(\d+))?(?:\s+TIMES)?", re.I)
_DEPENDING_RE = re.compile(r"DEPENDING\s+ON\s+(\S+)", re.I)
_PLACEHOLDER_RE = re.compile(r":[A-Z0-9-]+:", re.I)


def _expand_pic(pic: str) -> str:
    """Expand repeat counts: 9(5)V99 -> 99999V99."""
    return re.sub(r"(.)\((\d+)\)", lambda m: m.group(1) * int(m.group(2)), pic.upper())


def _pic_to_field(name: str, pic: str, usage: str) -> Field:
    p = _expand_pic(pic.rstrip("."))
    signed = p.startswith("S")
    p = p.lstrip("S")
    if set(p) <= {"X", "A"}:
        if usage != "DISPLAY":
            raise CopybookError(f"{name}: alphanumeric field cannot be {usage}")
        return Field(name, 0, len(p), "alnum")
    if not set(p) <= {"9", "V"}:
        raise CopybookError(f"{name}: unsupported PIC {pic}")
    int_part, _, dec_part = p.partition("V")
    digits = len(int_part) + len(dec_part)
    scale = len(dec_part)
    if usage == "COMP-3":
        return Field(name, 0, digits // 2 + 1, "packed", digits, scale, signed)
    if usage in ("COMP", "BINARY", "COMP-4"):
        length = 2 if digits <= 4 else 4 if digits <= 9 else 8
        return Field(name, 0, length, "binary", digits, scale, signed)
    return Field(name, 0, digits, "zoned", digits, scale, signed)


def _is_fixed_format(line: str) -> bool:
    """Columns 1-6 are a sequence/change-tag area when they are blank or one unbroken token."""
    area = line[:6]
    if len(line) > 6 and area.strip() == "":
        return True
    # A 6-character tag (C19537, 000100) followed by nothing, a space or an indicator.
    return len(area) == 6 and " " not in area and (len(line) == 6 or line[6] in " */-D")


def _statements(text: str, replacements: dict[str, str] | None) -> list[str]:
    """Strip sequence/comment columns, apply REPLACING, split into '.'-terminated statements."""
    lines = []
    for raw in text.splitlines():
        line = raw.rstrip("\r\n")
        if _is_fixed_format(line):
            if line[6:7] in ("*", "/"):
                continue
            line = line[7:72]
        elif line.lstrip().startswith("*"):
            continue
        lines.append(line)
    body = " ".join(lines)
    for old, new in (replacements or {}).items():
        body = body.replace(old, new)
    left = sorted(set(_PLACEHOLDER_RE.findall(body)))
    if left:
        raise CopybookError(
            f"copybook has COPY REPLACING placeholders with no value: {', '.join(left)} "
            "(pass them with --replace, e.g. --replace :PREF:= --replace :LB:=05)")
    # A '.' ends a statement only when followed by whitespace, so 'VALUE +80.' and PIC 9V99 are safe.
    return [s.strip() for s in re.split(r"\.(?=\s|$)", body) if s.strip()]


def _parse_tree(text: str, replacements: dict[str, str] | None) -> _Node:
    root = _Node(0, "ROOT", None, "DISPLAY", 1)
    stack = [root]
    filler_n = 0
    for stmt in _statements(text, replacements):
        tokens = stmt.split()
        if not tokens[0].isdigit():
            raise CopybookError(f"cannot parse: {stmt[:80]!r}")
        level = int(tokens[0])
        if level == 88:
            continue
        if level in (66, 77):
            raise CopybookError(f"level {level} not supported")
        upper = stmt.upper()
        if " REDEFINES " in f" {upper} ":
            raise CopybookError(f"REDEFINES not supported: {stmt[:80]!r}")
        name = tokens[1].upper() if len(tokens) > 1 and not tokens[1].upper().startswith("PIC") else "FILLER"
        if name == "FILLER":
            filler_n += 1
            name = f"FILLER-{filler_n}"
        pic_m = _PIC_RE.search(stmt)
        occ_m = _OCCURS_RE.search(stmt)
        dep_m = _DEPENDING_RE.search(stmt)
        usage = "DISPLAY"
        for u in ("COMP-3", "COMPUTATIONAL-3", "COMP-4", "BINARY", "COMP"):
            if re.search(rf"(?<![\w-]){u}(?![\w-])", upper):
                usage = "COMP-3" if u == "COMPUTATIONAL-3" else u
                break
        occurs, min_occurs = 1, 0
        if occ_m:
            if occ_m.group(2):                       # OCCURS m TO n
                min_occurs, occurs = int(occ_m.group(1)), int(occ_m.group(2))
            else:
                occurs = int(occ_m.group(1))
        if dep_m and not (occ_m and occ_m.group(2)):
            raise CopybookError(f"DEPENDING ON needs 'OCCURS m TO n': {stmt[:80]!r}")
        node = _Node(level, name, pic_m.group(1) if pic_m else None, usage, occurs,
                     depending_on=dep_m.group(1).upper() if dep_m else None, min_occurs=min_occurs)
        while stack[-1].level >= level:
            stack.pop()
        parent = stack[-1]
        if usage == "DISPLAY" and parent.usage != "DISPLAY":     # group USAGE applies to children
            node.usage = parent.usage
        parent.children.append(node)
        stack.append(node)
    return root


def _flatten(node: _Node, offset: int, suffix: str, out: list[Field]) -> int:
    for i in range(node.occurs):
        sfx = suffix + (f"-{i + 1}" if node.occurs > 1 else "")
        if node.pic is not None:
            f = _pic_to_field(node.name + sfx, node.pic, node.usage)
            out.append(replace(f, offset=offset))
            offset += f.length
        else:
            for child in node.children:
                offset = _flatten(child, offset, sfx, out)
    return offset


def _walk(nodes: list[_Node]):
    for n in nodes:
        yield n
        yield from _walk(n.children)


def parse_layout(text: str, replacements: dict[str, str] | None = None) -> Layout:
    """Parse a copybook into a Layout (fixed fields + optional trailing segment table)."""
    root = _parse_tree(text, replacements)
    if not root.children:
        raise CopybookError("no fields found")
    odo = [n for n in _walk(root.children) if n.depending_on]
    if len(odo) > 1:
        raise CopybookError("more than one OCCURS DEPENDING ON is not supported")

    fields: list[Field] = []
    offset = 0
    seg: SegmentTable | None = None
    odo_node = odo[0] if odo else None

    def place(nodes: list[_Node], suffix: str = "") -> None:
        nonlocal offset, seg
        for n in nodes:
            if seg is not None:
                raise CopybookError(f"{n.name} follows the OCCURS DEPENDING ON table; "
                                    "only a table at the end of the record is supported")
            if n is odo_node:
                one = _Node(n.level, n.name, n.pic, n.usage, 1, n.children)
                seg_fields: list[Field] = []
                seg_len = _flatten(one, 0, "", seg_fields)
                seg = SegmentTable(n.name, n.depending_on, n.min_occurs, n.occurs, seg_fields, seg_len)
            elif n.pic is None and odo_node in list(_walk(n.children)):
                place(n.children, suffix)           # descend into the group that holds the table
            else:
                offset = _flatten(n, offset, suffix, fields)

    place(root.children)
    if seg is not None and seg.counter not in {f.name for f in fields}:
        raise CopybookError(f"DEPENDING ON field {seg.counter} must come before the table")
    return Layout(fields, offset, seg)


def parse_copybook(text: str, replacements: dict[str, str] | None = None) -> tuple[list[Field], int]:
    """Fixed-length layouts only: return (fields, record_length)."""
    layout = parse_layout(text, replacements)
    if layout.is_variable:
        raise CopybookError("copybook has OCCURS DEPENDING ON; use parse_layout()")
    return layout.fields, layout.fixed_length
