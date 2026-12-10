# certifieddata-verify (Python)

Check CertifiedData records on your own machine: [Certified Dataset Records (CDR v1)](https://certifieddata.io/spec/cdr/v1),
[Croissant](https://docs.mlcommons.org/croissant/) files that carry one, and CertifiedData manifest certificates.
It uses RFC 8785 canonical JSON and Ed25519, the same as production, and works out every verdict
locally. It never takes a server's "verified: true" on trust.

This is the Python twin of the reference verifier, [`@certifieddata/verify`](https://www.npmjs.com/package/@certifieddata/verify)
on npm, and gives the same results on the same [test vectors](https://certifieddata.io/spec/cdr/v1#test-vectors).

```bash
pip install certifieddata-verify

# a record and the folder its files are in
cdr-verify dataset.cdr.json --dir ./data

# a Croissant file with a cdr:record block (files are looked for next to it)
cdr-verify croissant.json
```

Exit codes, the same as the npm verifier since 0.3.1 (Python 0.3.1): `0` VALID, `1` INVALID or DATASET_MISMATCH, `2` UNKNOWN_KEY,
`3` MALFORMED, `64` usage error. A record signed by a key listed under `revoked` or `retired` is INVALID (exit 1),
not UNKNOWN_KEY. With several files, you get the worst result. (0.2.0 used 3 for DATASET_MISMATCH
and 4 for MALFORMED.)

Since 0.3.3 the text output is the same, line for line, as `cd-verify` from the npm package, and a test checks that on every
test vector (`tests/test_cross_impl.py`). `--offline` is accepted too; with a local `--keys` file this tool never uses the network anyway.

Files in the folder that the record does not list are named in a note but do not fail the check; add `--strict` to
make them fail. Every result names the keys it trusted: a pass is only as good as where you got that keys file.

By default only CertifiedData's published keys are trusted. Pass `--keys <file-or-url>` to trust another
issuer. A record's own `issuer.keys_url` is never trusted automatically.

```python
from certifieddata_verify import load_keys, verify_cdr, verify_croissant
import json

keys = load_keys()  # https://certifieddata.io/.well-known/signing-keys.json
result = verify_croissant(json.load(open("croissant.json")), keys, dir="./data")
print(result["verdict"], result["assurance_level"], result["croissant"]["bound_files"])
```

A valid result means the record was signed by a key you trust, hasn't changed, and (if you gave the files)
your files are byte-for-byte the ones recorded. It doesn't mean the data is accurate, unbiased or that
anyone is compliant with a law.

Questions: [contact form](https://certifieddata.io/contact) or [GitHub issues](https://github.com/certifieddata/certifieddata-public/issues).
License: MIT.
