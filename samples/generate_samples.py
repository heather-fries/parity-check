"""Build a synthetic legacy EBCDIC file, a "new system" CSV with planted defects,
and an answer key listing every defect that was planted.

    python samples/generate_samples.py            # writes into samples/

The answer key is what makes this a real test: the tool's report is checked
against defects it never saw being planted (see tests/test_end_to_end.py).
All data is random and fake. MBIs and NPIs are generated, not real
(NPIs start with 9, which no real NPI does).
"""

from __future__ import annotations

import csv
import random
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from parity_check.copybook import parse_copybook  # noqa: E402
from parity_check.records import encode_record  # noqa: E402

HERE = Path(__file__).resolve().parent
HCPCS = ["99213", "99214", "99215", "80053", "85025", "93000", "71046", "G0439", "36415", "97110"]
DX = ["E119", "I10", "J449", "M545", "E785", "N179", "Z0000", "R0602", "K219", "F329"]
TYPES = ["IP", "OP", "SN", "HH", "PB", "DM"]
MBI_LETTERS = "ACDEFGHJKMNPQRTUVWXY"

COLUMNS = ["claim_id", "mbi", "claim_type", "from_date", "thru_date", "provider_npi", "hcpcs_code",
           "units", "billed_amount", "paid_amount", "claim_status",
           "dx_code_1", "dx_code_2", "dx_code_3", "dx_code_4"]


def fake_mbi(r: random.Random) -> str:
    """Random 11-character ID shaped like an MBI. Not a real identifier."""
    digit, alnum = "0123456789", MBI_LETTERS + "0123456789"
    pattern = ["123456789", MBI_LETTERS, alnum, digit, MBI_LETTERS, alnum, digit,
               MBI_LETTERS, MBI_LETTERS, digit, digit]
    return "".join(r.choice(p) for p in pattern)


def make_claim(r: random.Random, n: int) -> dict:
    start = date(2026, 1, 1) + timedelta(days=r.randrange(300))
    end = start + timedelta(days=r.choice([0, 0, 0, 1, 3, 5, 12]))
    billed = Decimal(r.randrange(2500, 950000)) / 100
    paid = (billed * Decimal(r.choice(["0.42", "0.55", "0.61", "0.80", "0"]))).quantize(Decimal("0.01"))
    status = r.choice("PPPPPDA")
    if r.random() < 0.06:                      # adjustment claims carry negative amounts
        paid, status = -paid if paid else Decimal("-12.50"), "A"
    dx = r.sample(DX, r.randint(1, 4)) + [""] * 4
    return {
        "CLM-ID": f"SYN26{n:010d}",
        "MBI": fake_mbi(r),
        "CLM-TYPE": r.choice(TYPES),
        "FROM-DT": int(start.strftime("%Y%m%d")),
        "THRU-DT": int(end.strftime("%Y%m%d")),
        "PROVIDER-NPI": 9000000000 + r.randrange(10**9),
        "HCPCS-CD": r.choice(HCPCS),
        "UNITS": r.randint(1, 12),
        "BILLED-AMT": billed,
        "PAID-AMT": paid,
        "CLM-STATUS": status,
        "DX-CD-1": dx[0], "DX-CD-2": dx[1], "DX-CD-3": dx[2], "DX-CD-4": dx[3],
    }


def to_new_row(c: dict) -> dict:
    """What a correct modernized system would output for this claim."""
    d = lambda v: date(v // 10000, v // 100 % 100, v % 100).isoformat()  # noqa: E731
    return {
        "claim_id": c["CLM-ID"], "mbi": c["MBI"], "claim_type": c["CLM-TYPE"],
        "from_date": d(c["FROM-DT"]), "thru_date": d(c["THRU-DT"]),
        "provider_npi": str(c["PROVIDER-NPI"]), "hcpcs_code": c["HCPCS-CD"],
        "units": str(c["UNITS"]), "billed_amount": f"{c['BILLED-AMT']:.2f}",
        "paid_amount": f"{c['PAID-AMT']:.2f}", "claim_status": c["CLM-STATUS"],
        "dx_code_1": c["DX-CD-1"], "dx_code_2": c["DX-CD-2"],
        "dx_code_3": c["DX-CD-3"], "dx_code_4": c["DX-CD-4"],
    }


def build(out_dir: Path = HERE, count: int = 500, seed: int = 2026) -> list[dict]:
    r = random.Random(seed)
    fields, reclen = parse_copybook((HERE / "claims.cpy").read_text())
    claims = [make_claim(r, i + 1) for i in range(count)]

    with open(out_dir / "legacy_claims.dat", "wb") as fh:
        for c in claims:
            fh.write(encode_record(c, fields, reclen))

    rows = [to_new_row(c) for c in claims]
    key: list[dict] = []
    pool = list(range(count))
    r.shuffle(pool)

    def take(n, pred=lambda i: True):
        """Pick n not-yet-used records, so each record carries at most one defect."""
        picked = [i for i in pool if pred(i)][:n]
        for i in picked:
            pool.remove(i)
        return picked

    def plant(i, field, category, new_value):
        key.append({"claim_id": claims[i]["CLM-ID"], "field": field, "category": category,
                    "planted_value": new_value})
        rows[i][rules_name[field]] = new_value

    rules_name = {"PAID-AMT": "paid_amount", "BILLED-AMT": "billed_amount", "DX-CD-1": "dx_code_1",
                  "FROM-DT": "from_date", "THRU-DT": "thru_date", "UNITS": "units",
                  "CLM-STATUS": "claim_status", "HCPCS-CD": "hcpcs_code"}

    # Rounding: half-cent handled differently (off by one cent).
    for i in take(5, lambda i: claims[i]["PAID-AMT"] > 1):
        plant(i, "PAID-AMT", "rounding", f"{claims[i]['PAID-AMT'] + Decimal('0.01'):.2f}")
    # Sign flip: adjustment amounts lose their sign.
    for i in take(2, lambda i: claims[i]["PAID-AMT"] < 0):
        plant(i, "PAID-AMT", "sign_flip", f"{-claims[i]['PAID-AMT']:.2f}")
    # Scale: the implied decimal (V99) was ignored, so 123.45 became 12345.
    for i in take(3):
        plant(i, "BILLED-AMT", "scale", f"{claims[i]['BILLED-AMT'] * 100:.2f}")
    # Truncation: target column too short for 7-character diagnosis codes.
    for i in take(3, lambda i: len(claims[i]["DX-CD-1"]) > 4):
        plant(i, "DX-CD-1", "truncation", claims[i]["DX-CD-1"][:4])
    # Date format: one code path still writes CCYYMMDD.
    for i in take(2):
        plant(i, "FROM-DT", "date_format", str(claims[i]["FROM-DT"]))
    # Off-by-one day (time zone or end-of-day bug).
    for i in take(2):
        d = date.fromisoformat(rows[i]["thru_date"]) + timedelta(days=1)
        plant(i, "THRU-DT", "value_mismatch", d.isoformat())
    # Default value lost: units came through blank.
    for i in take(2):
        plant(i, "UNITS", "null_vs_value", "")
    # Status code lower-cased by the new system.
    for i in take(3):
        plant(i, "CLM-STATUS", "case", claims[i]["CLM-STATUS"].lower())
    # Harmless: trailing spaces on HCPCS. The rules say trim, so these must NOT be reported.
    for i in take(4):
        rows[i]["hcpcs_code"] = claims[i]["HCPCS-CD"] + "  "

    # Records dropped by the new system.
    for i in take(3):
        key.append({"claim_id": claims[i]["CLM-ID"], "field": "", "category": "missing_in_new",
                    "planted_value": ""})
        rows[i] = None
    rows = [x for x in rows if x is not None]
    # Records that exist only in the new system.
    for n in (1, 2):
        extra = to_new_row(make_claim(r, 900000 + n))
        rows.append(extra)
        key.append({"claim_id": extra["claim_id"], "field": "", "category": "extra_in_new",
                    "planted_value": ""})

    r.shuffle(rows)
    with open(out_dir / "new_claims.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    with open(out_dir / "answer_key.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["claim_id", "field", "category", "planted_value"])
        w.writeheader()
        w.writerows(sorted(key, key=lambda k: (k["category"], k["claim_id"])))
    return key


if __name__ == "__main__":
    k = build()
    print(f"Wrote legacy_claims.dat, new_claims.csv and answer_key.csv ({len(k)} planted defects) to {HERE}")
