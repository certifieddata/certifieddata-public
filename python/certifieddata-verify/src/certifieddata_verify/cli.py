"""cdr-verify: check a dataset folder against its signed record (CDR v1), or a Croissant file carrying one.

Runs offline when you pass --keys with a local file. Same verdicts and exit codes as the npm verifier.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .core import DEFAULT_KEYS_URL, is_cdr, is_croissant_with_cdr, load_keys, verify_cdr, verify_croissant

EXIT = {"VALID": 0, "INVALID": 1, "DATASET_MISMATCH": 1, "UNKNOWN_KEY": 2, "MALFORMED": 3}
RANK = {"VALID": 0, "UNKNOWN_KEY": 1, "DATASET_MISMATCH": 2, "INVALID": 3, "MALFORMED": 4}

EPILOG = """assurance levels (what the issuer says it did):
  fingerprinted     saw these exact bytes at this time. Nothing more.
  attested          the submitter made claims about the data; the issuer signed the fingerprint, not the claims
  generated         the issuer's own pipeline produced the files and recorded how
  reviewed          a named third party examined the claims and signed too (needs two valid signatures)

exit codes (the worst result across all files):
  0   VALID             signature good and every listed file matches
  1   INVALID           the record was changed after signing, or a signature is bad
  1   DATASET_MISMATCH  the record is fine but a file differs or is missing
  2   UNKNOWN_KEY       no signature from a key in the keys file you trust
  3   MALFORMED         not a readable record
  64  usage error

A record signed by a key listed under revoked or retired is INVALID (1), not UNKNOWN_KEY.

Spec: https://certifieddata.io/spec/cdr/v1"""


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # usage errors exit 64, like the npm verifier
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        sys.exit(64)


def main(argv=None) -> int:
    ap = _Parser(prog="cdr-verify", description=__doc__.strip().splitlines()[0], epilog=EPILOG,
                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help="*.cdr.json records or Croissant files with cdr:record")
    ap.add_argument("--keys", help="the issuer's public keys file (signing-keys.v1) to trust, as a path or URL. "
                    "Without it, CertifiedData's published keys are used. A pass is only as good as where you got this file.")
    ap.add_argument("--dir", help="folder holding the files the record lists (default: the record's own folder). "
                    "Files in it that the record does not list are named in a note.")
    ap.add_argument("--strict", action="store_true", help="also fail when the folder has files the record does not list")
    ap.add_argument("--record-only", action="store_true", help="check signature and manifest only, not the files")
    ap.add_argument("--offline", action="store_true", help="do not touch the network (use with --keys). "
                    "Accepted for parity with the npm verifier; with a local --keys file this tool is already offline.")
    ap.add_argument("--json", action="store_true", help="print JSON results")
    a = ap.parse_args(argv)
    if a.offline and (not a.keys or a.keys.startswith(("http://", "https://"))):
        print("✗ ERROR  no keys to check against offline. Pass --keys <keys.json> with the issuer's public keys file.", file=sys.stderr)
        return 2

    source = os.path.abspath(a.keys) if a.keys and not a.keys.startswith(("http://", "https://")) else (a.keys or f"CertifiedData's published keys, {DEFAULT_KEYS_URL}")
    try:
        keys = load_keys(a.keys)
    except (ValueError, OSError) as e:
        print(f"✗ ERROR  {e}", file=sys.stderr)
        return 2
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
            ignore = [os.path.abspath(path)] + ([os.path.abspath(a.keys)] if a.keys and os.path.exists(a.keys) else [])
            if is_croissant_with_cdr(doc):
                r = verify_croissant(doc, keys, dir=d, strict=a.strict, ignore=ignore)
            elif is_cdr(doc):
                r = verify_cdr(doc, keys, dir=d, strict=a.strict, ignore=ignore)
            else:
                r = {"verdict": "MALFORMED", "reason": "not a CDR record or a Croissant file with cdr:record", "checks": []}
        r["file"] = path
        r["trusted_keys"] = source
        results.append(r)
        if RANK[r["verdict"]] > RANK[worst]:
            worst = r["verdict"]
        if not a.json:
            sys.stdout.write(format_record(r))
    if a.json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2))
    return EXIT[worst]


def format_record(r: dict) -> str:
    """Same text as the npm verifier's formatRecord (no colour)."""
    v = r["verdict"]
    head = "✓ VALID" if v == "VALID" else ("? UNKNOWN_KEY" if v == "UNKNOWN_KEY" else f"✗ {v}")
    lines = [f"{head}  record {r.get('record_id') or '(unknown)'}"]
    if r.get("dataset"):
        lines.append(f"    dataset     {r['dataset']}")
    if r.get("assurance_level"):
        lines.append(f"    assurance   {r['assurance_level']}")
    if r.get("issuer"):
        lines.append(f"    issuer      {r['issuer']}")
    if r.get("valid_signers"):
        lines.append(f"    signed by   {', '.join(r['valid_signers'])}")
    if r.get("trusted_keys"):
        lines.append(f"    keys from   {r['trusted_keys']}")
    for c in r.get("checks", []):
        mark = "ok  " if c["result"] == "pass" else ("skip" if c["result"] == "skipped" else "FAIL")
        lines.append(f"    {mark} {c['name']}" + (f"  ({c['detail']})" if c.get("detail") else ""))
    unbound = (r.get("croissant") or {}).get("unbound_files") or []
    if unbound:
        lines.append(f"    note: Croissant entries not covered by the record: {', '.join(unbound)}")
    extra = r.get("unlisted_files") or []
    if extra and not any(c["name"] == "unlisted files" for c in r.get("checks", [])):
        one = len(extra) == 1
        lines.append(f"    note: {len(extra)} file{'' if one else 's'} in the folder {'is' if one else 'are'} not in the record and "
                     f"{'was' if one else 'were'} not checked: {', '.join(extra)} (--strict fails on this)")
    lines.append(f"    {r.get('reason', '')}")
    if r.get("trusted_keys") and v in ("VALID", "UNKNOWN_KEY"):
        lines.append("    Trust comes from where you got that keys file. This check can't tell you whether the signer is who they say.")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
