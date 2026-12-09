"""cdr-verify: check Certified Dataset Records and Croissant files carrying one.

Exit codes: 0 VALID, 1 INVALID, 2 UNKNOWN_KEY, 3 DATASET_MISMATCH, 4 MALFORMED
(the worst result across all files). Same codes as the npm verifier.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .core import is_cdr, is_croissant_with_cdr, load_keys, verify_cdr, verify_croissant

EXIT = {"VALID": 0, "INVALID": 1, "UNKNOWN_KEY": 2, "DATASET_MISMATCH": 3, "MALFORMED": 4}
RANK = {"VALID": 0, "UNKNOWN_KEY": 1, "DATASET_MISMATCH": 2, "MALFORMED": 3, "INVALID": 4}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cdr-verify", description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+", help="*.cdr.json records or Croissant files with cdr:record")
    ap.add_argument("--keys", help="keys document to trust (file or URL). Default: CertifiedData's published keys. A record's own issuer.keys_url is never trusted automatically.")
    ap.add_argument("--dir", help="folder holding the data files (default: the record's own folder)")
    ap.add_argument("--record-only", action="store_true", help="check signature and manifest only, not the files")
    ap.add_argument("--json", action="store_true", help="print JSON results")
    a = ap.parse_args(argv)

    keys = load_keys(a.keys)
    worst = "VALID"
    results = []
    for path in a.files:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError) as e:
            r = {"verdict": "MALFORMED", "reason": str(e), "checks": []}
        else:
            d = None if a.record_only else (a.dir or os.path.dirname(os.path.abspath(path)))
            if is_croissant_with_cdr(doc):
                r = verify_croissant(doc, keys, dir=d)
            elif is_cdr(doc):
                r = verify_cdr(doc, keys, dir=d)
            else:
                r = {"verdict": "MALFORMED", "reason": "not a CDR record or a Croissant file with cdr:record", "checks": []}
        r["file"] = path
        results.append(r)
        if RANK[r["verdict"]] > RANK[worst]:
            worst = r["verdict"]
        if not a.json:
            lvl = f" [{r.get('assurance_level')}]" if r.get("assurance_level") else ""
            print(f"{r['verdict']}{lvl}  {path}  {r.get('reason', '')}")
            for c in r.get("checks", []):
                if c["result"] != "pass":
                    print(f"    {c['result']:<7} {c['name']}  {c.get('detail', '')}")
    if a.json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2))
    return EXIT[worst]


if __name__ == "__main__":
    sys.exit(main())
