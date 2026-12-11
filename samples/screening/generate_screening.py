"""Build a synthetic variable-length screening-history aux file (OCCURS DEPENDING ON),
the "new system" CSV (one row per service segment) with planted defects, and an answer key.

    python samples/screening/generate_screening.py

Realistic quirks carried over from real aux files, all with fake data:
  - records vary in length (30 bytes + 10 per segment), with no RDWs
  - service dates are packed Julian CCYYDDD
  - UNITS and OVERRIDE-IND were added to the layout later (change tags S00230, S00310),
    so segments written before then hold low-values (X'00') in those bytes
"""

from __future__ import annotations

import csv
import random
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from parity_check.copybook import parse_layout  # noqa: E402
from parity_check.records import encode_layout_record  # noqa: E402

REPLACE = {":PFX:": "SA-", ":L1:": "05", ":L2:": "10", ":L3:": "15"}
HCPCS = ["77067", "77063", "G0104", "G0105", "G0121", "82270", "G0101", "Q0091", "G0439"]
LETTERS = "ACDEFGHJKMNPQRTUVWXY"
UNITS_ADDED = date(2019, 1, 1)      # segments before this date hold low-values in UNITS / OVERRIDE-IND

COLUMNS = ["bene_id", "hcpcs_code", "risk_ind", "seg_count", "seg_no", "mod_type",
           "svc_date", "claim_type", "serv_type", "units", "override_ind"]


def fake_id(r: random.Random) -> str:
    """11 characters, MBI-shaped, random. Not a real identifier."""
    d, a = "0123456789", LETTERS + "0123456789"
    return "".join(r.choice(p) for p in ["123456789", LETTERS, a, d, LETTERS, a, d, LETTERS, LETTERS, d, d])


def julian(d: date) -> int:
    return d.year * 1000 + d.timetuple().tm_yday


def make_records(r: random.Random, beneficiaries: int) -> list[dict]:
    recs = []
    for _ in range(beneficiaries):
        bene = fake_id(r)
        for code in r.sample(HCPCS, r.randint(1, 4)):
            n = r.choice([0, 1, 1, 1, 2, 2, 3, 4, 6])
            dates = sorted(date(2004, 1, 1) + timedelta(days=r.randrange(8000)) for _ in range(n))
            segs = []
            for dt in dates:
                old = dt < UNITS_ADDED
                segs.append({
                    "SA-MOD-TYPE": r.choice("PPPT "),
                    "SA-SVC-DATE": julian(dt),
                    "SA-CLAIM-TYPE": r.choice("BBO"),
                    "SA-SERV-TYPE": r.choice("1152 "),
                    "SA-UNITS": b"\x00" if old else r.randint(0, 1),
                    "SA-OVERRIDE-IND": b"\x00" if old else r.choice("  Y"),
                    "_date": dt,
                })
            recs.append({"SA-BENE-ID": bene, "SA-HCPCS-CODE": code,
                         "SA-RISK-IND": r.choice("  NNH"), "segs": segs})
    return recs


def new_rows(rec: dict) -> list[dict]:
    """What a correct modernized system outputs: one row per segment (seg_no 0 if none).
    Low-values in UNITS / OVERRIDE-IND become blank."""
    base = {"bene_id": rec["SA-BENE-ID"], "hcpcs_code": rec["SA-HCPCS-CODE"],
            "risk_ind": rec["SA-RISK-IND"].strip(), "seg_count": str(len(rec["segs"]))}
    if not rec["segs"]:
        return [{**base, "seg_no": "0", **{c: "" for c in COLUMNS[5:]}}]
    rows = []
    for k, s in enumerate(rec["segs"], 1):
        rows.append({**base, "seg_no": str(k),
                     "mod_type": s["SA-MOD-TYPE"].strip(), "svc_date": s["_date"].isoformat(),
                     "claim_type": s["SA-CLAIM-TYPE"], "serv_type": s["SA-SERV-TYPE"].strip(),
                     "units": "" if isinstance(s["SA-UNITS"], bytes) else str(s["SA-UNITS"]),
                     "override_ind": "" if isinstance(s["SA-OVERRIDE-IND"], bytes) else s["SA-OVERRIDE-IND"].strip()})
    return rows


def build(out_dir: Path = HERE, beneficiaries: int = 120, seed: int = 2026) -> list[dict]:
    r = random.Random(seed)
    layout = parse_layout((HERE / "screening_aux.cpy").read_text(), REPLACE)
    recs = make_records(r, beneficiaries)

    with open(out_dir / "screening_aux.dat", "wb") as fh:
        for rec in recs:
            segs = [{k: v for k, v in s.items() if not k.startswith("_")} for s in rec["segs"]]
            fh.write(encode_layout_record(rec, segs, layout))

    rows = [row for rec in recs for row in new_rows(rec)]
    key: list[dict] = []
    pool = list(range(len(rows)))
    r.shuffle(pool)

    def take(n, pred=lambda i: True):
        picked = [i for i in pool if pred(i)][:n]
        for i in picked:
            pool.remove(i)
        return picked

    def rid(row):
        return f"{row['bene_id']}|{row['hcpcs_code']}|{row['seg_no']}"

    def plant(i, field, category, col, value):
        key.append({"key": rid(rows[i]), "field": field, "category": category, "planted_value": value})
        rows[i][col] = value

    has_seg = lambda i: rows[i]["seg_no"] != "0"  # noqa: E731
    # Julian conversion bug: day-of-year treated as 0-based, so every date lands a day late.
    for i in take(3, has_seg):
        d = date.fromisoformat(rows[i]["svc_date"]) + timedelta(days=1)
        plant(i, "SA-SVC-DATE", "value_mismatch", "svc_date", d.isoformat())
    # Raw Julian copied through instead of converted.
    for i in take(2, has_seg):
        d = date.fromisoformat(rows[i]["svc_date"])
        plant(i, "SA-SVC-DATE", "date_format", "svc_date", str(julian(d)))
    # Low-values turned into 0 instead of blank (the lenient-reader bug).
    for i in take(3, lambda i: has_seg(i) and rows[i]["units"] == ""):
        plant(i, "SA-UNITS", "null_vs_value", "units", "0")
    # Risk indicator lost.
    for i in take(2, lambda i: rows[i]["risk_ind"] in ("N", "H")):
        plant(i, "SA-RISK-IND", "null_vs_value", "risk_ind", "")
    # A segment dropped by the new system (the count is still copied from the header).
    for i in take(2, has_seg):
        key.append({"key": rid(rows[i]), "field": "", "category": "missing_in_new", "planted_value": ""})
        rows[i] = None
    rows = [x for x in rows if x is not None]
    # A segment only the new system has.
    extra = dict(next(x for x in rows if x["seg_no"] != "0"))
    extra["seg_no"] = "79"
    rows.append(extra)
    key.append({"key": rid(extra), "field": "", "category": "extra_in_new", "planted_value": ""})

    with open(out_dir / "new_screening.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    with open(out_dir / "answer_key.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["key", "field", "category", "planted_value"])
        w.writeheader()
        w.writerows(sorted(key, key=lambda k: (k["category"], k["key"])))
    return key


if __name__ == "__main__":
    k = build()
    print(f"Wrote screening_aux.dat, new_screening.csv and answer_key.csv ({len(k)} planted defects) to {HERE}")
