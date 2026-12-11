"""The independent check: generate fresh data with planted defects, run the tool,
and require that its findings equal the answer key exactly.

No missed defects (false negatives) and no invented ones (false positives).
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "samples"))

import generate_samples  # noqa: E402
from parity_check.cli import main  # noqa: E402
import json  # noqa: E402


def test_report_matches_answer_key(tmp_path):
    generate_samples.build(out_dir=tmp_path, count=500, seed=7)
    with open(tmp_path / "answer_key.csv") as fh:
        expected = {(r["claim_id"], r["field"], r["category"]) for r in csv.DictReader(fh)}

    code = main(["--copybook", str(ROOT / "samples" / "claims.cpy"),
                 "--legacy", str(tmp_path / "legacy_claims.dat"),
                 "--new", str(tmp_path / "new_claims.csv"),
                 "--rules", str(ROOT / "samples" / "rules.json"),
                 "--out", str(tmp_path / "report")])
    assert code == 1   # differences found -> non-zero exit, so a pipeline would stop

    out = json.loads((tmp_path / "report.json").read_text())
    found = {(d["key"], d["field"], d["category"]) for d in out["diffs"]}
    found |= {(k, "", "missing_in_new") for k in out["missing_in_new"]}
    found |= {(k, "", "extra_in_new") for k in out["extra_in_new"]}

    assert found - expected == set(), "false positives"
    assert expected - found == set(), "missed defects"


def test_clean_run_passes(tmp_path):
    """Same file on both sides (no defects planted) must pass with exit code 0."""
    generate_samples.build(out_dir=tmp_path, count=50, seed=11)
    # Rebuild a defect-free CSV from the legacy file itself.
    from parity_check.copybook import parse_copybook
    from parity_check.records import read_records
    fields, reclen = parse_copybook((ROOT / "samples" / "claims.cpy").read_text())
    rows = []
    for _, rec in read_records(str(tmp_path / "legacy_claims.dat"), fields, reclen):
        c = {k: (v.strip() if isinstance(v, str) else v) for k, v in rec.items()}
        c["FROM-DT"], c["THRU-DT"], c["PROVIDER-NPI"], c["UNITS"] = (
            int(c["FROM-DT"]), int(c["THRU-DT"]), int(c["PROVIDER-NPI"]), int(c["UNITS"]))
        rows.append(generate_samples.to_new_row(c))
    with open(tmp_path / "clean.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=generate_samples.COLUMNS)
        w.writeheader()
        w.writerows(rows)

    code = main(["--copybook", str(ROOT / "samples" / "claims.cpy"),
                 "--legacy", str(tmp_path / "legacy_claims.dat"),
                 "--new", str(tmp_path / "clean.csv"),
                 "--rules", str(ROOT / "samples" / "rules.json"),
                 "--out", str(tmp_path / "report")])
    assert code == 0
