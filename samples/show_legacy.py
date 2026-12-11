"""Shortcut: view the sample claims file. For any other file use parity-view directly.

    python samples/show_legacy.py            # first record
    python samples/show_legacy.py 3          # first 3 records
    python samples/show_legacy.py --csv      # also write samples/legacy_claims_readable.csv
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from parity_check.view import main  # noqa: E402

args = sys.argv[1:]
count = next((a for a in args if a.isdigit()), "1")
argv = ["--copybook", str(HERE / "claims.cpy"), "--file", str(HERE / "legacy_claims.dat"), "-n", count]
if "--csv" in args:
    argv += ["--csv", str(HERE / "legacy_claims_readable.csv")]
sys.exit(main(argv))
