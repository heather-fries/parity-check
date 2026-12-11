"""Turn a comparison Result into a Markdown report (for people) and JSON (for pipelines)."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone

from .compare import CATEGORIES, Result


def _pct(n: int, d: int) -> str:
    return f"{(100 * n / d):.1f}%" if d else "n/a"


def _show(v: str) -> str:
    return "*(blank)*" if v.strip() == "" else f"`{v}`"


def to_markdown(res: Result, legacy_name: str, new_name: str, sample_size: int = 5) -> str:
    status = "PASS" if res.passed else "FAIL"
    lines = [
        f"# Parity report: {status}",
        "",
        f"Legacy: `{legacy_name}`  ",
        f"New: `{new_name}`  ",
        f"Run: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "## Summary",
        "",
        "| Measure | Count | Share of legacy |",
        "| --- | ---: | ---: |",
        f"| Legacy rows | {res.legacy_count} | 100% |",
        f"| New rows | {res.new_count} | {_pct(res.new_count, res.legacy_count)} |",
        f"| Matched by key | {res.matched} | {_pct(res.matched, res.legacy_count)} |",
        f"| Matched and identical | {res.identical} | {_pct(res.identical, res.legacy_count)} |",
        f"| Missing from new | {len(res.missing_in_new)} | {_pct(len(res.missing_in_new), res.legacy_count)} |",
        f"| Extra in new | {len(res.extra_in_new)} | |",
        f"| Duplicate keys (legacy / new) | {len(res.duplicate_keys['legacy'])} / {len(res.duplicate_keys['new'])} | |",
        f"| Field differences | {len(res.diffs)} | |",
        "",
    ]

    if res.diffs:
        by_cat = res.by_category()
        lines += ["## Differences by likely cause", "",
                  "| Category | Count | What it usually means |", "| --- | ---: | --- |"]
        for cat, n in by_cat.most_common():
            lines.append(f"| {cat} | {n} | {CATEGORIES[cat]} |")
        lines.append("")

        by_field = res.by_field()
        cats = [c for c in CATEGORIES if c in by_cat]
        lines += ["## Differences by field", "",
                  "| Field | Total | " + " | ".join(cats) + " |",
                  "| --- | ---: | " + " | ".join("---:" for _ in cats) + " |"]
        for fname in sorted(by_field, key=lambda f: -sum(by_field[f].values())):
            c = by_field[fname]
            lines.append(f"| {fname} | {sum(c.values())} | " + " | ".join(str(c.get(x, "")) for x in cats) + " |")
        lines.append("")

        lines += [f"## Examples (up to {sample_size} per field and category)", "",
                  "| Key | Field | Category | Legacy | New |", "| --- | --- | --- | --- | --- |"]
        seen: dict[tuple, int] = {}
        for d in res.diffs:
            k = (d.field, d.category)
            if seen.get(k, 0) >= sample_size:
                continue
            seen[k] = seen.get(k, 0) + 1
            lines.append(f"| {d.key} | {d.field} | {d.category} | {_show(d.legacy)} | {_show(d.new)} |")
        lines.append("")

    for title, keys in (("Missing from new", res.missing_in_new), ("Extra in new", res.extra_in_new)):
        if keys:
            shown = ", ".join(f"`{k}`" for k in keys[:25])
            more = f" and {len(keys) - 25} more" if len(keys) > 25 else ""
            lines += [f"## {title}", "", shown + more, ""]

    untouched = [f for f in res.fields_compared if f not in res.by_field()]
    if untouched:
        lines += ["## Fields with no differences", "", ", ".join(untouched), ""]
    return "\n".join(lines)


def to_json(res: Result) -> str:
    return json.dumps({
        "passed": res.passed,
        "legacy_count": res.legacy_count,
        "new_count": res.new_count,
        "matched": res.matched,
        "identical": res.identical,
        "missing_in_new": res.missing_in_new,
        "extra_in_new": res.extra_in_new,
        "duplicate_keys": res.duplicate_keys,
        "by_category": dict(res.by_category()),
        "by_field": {k: dict(v) for k, v in res.by_field().items()},
        "diffs": [asdict(d) for d in res.diffs],
    }, indent=2)
