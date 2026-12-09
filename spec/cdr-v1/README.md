# Certified Dataset Record (CDR) v1

**Version 1.0, December 9, 2026.** Canonical page: https://certifieddata.io/spec/cdr/v1
This file mirrors it. Text: CC BY 4.0. Schema, vectors and verifiers: Apache-2.0.
The key words MUST, SHOULD and MAY are used as in RFC 2119.

A CDR is a small signed file that says: these were the exact files of this dataset at this time, here is
roughly where they came from, and here is what this record does *not* prove. Anyone can check one without
asking the issuer.

- JSON Schema: [`schema.json`](schema.json) (also at https://certifieddata.io/spec/cdr/v1/schema.json)
- Test vectors: [`vectors/`](vectors/)
- Croissant vocabulary: https://certifieddata.io/ns/cdr (namespace `https://certifieddata.io/ns/cdr#`)
- Verifiers: [`@certifieddata/verify`](https://github.com/certifieddata/verify) (npm) and
  [`certifieddata-verify`](../../python/certifieddata-verify/) (Python)

CDR v1 is the dataset profile of the CertifiedData certificate format ([certificate schema](../certificate-schema.md)).
Existing certificates stay valid as they are. A CertifiedData `MANIFEST` certificate corresponds to the
`fingerprinted` level, and a certified synthetic dataset to `generated`.

## 1. Purpose

A CDR lets a stranger check a dataset: that the files are the ones recorded, who recorded them, and at what
level of assurance. It says nothing about whether the data is good, fair or legal to use, and says so in the
record itself.

## 2. Who can issue

Anyone. An issuer publishes a keys document (signing-keys.v1) at a URL it controls. A verifier decides which
issuers it trusts and never trusts a key just because a record names it.

## 3. The record

Required: `schema_version` (`certifieddata.cdr.v1`), `record_id`, `issued_at`, `issuer`, `assurance_level`,
`dataset`, `files`, `manifest_sha256`, `attests`, `does_not_attest`.
Optional: `columns`, `origin`, `privacy`, `documentation`, `supersedes`, `verify_url`.
The JSON Schema is the normative list. A payload MUST NOT contain email addresses, user ids or other personal data.

## 4. Files and the manifest hash

Each `files` entry has `path`, `sha256` (lowercase hex of the bytes) and `size_bytes`, optionally `rows` and
`media_type`. Paths MUST be relative, use `/` and contain no `..`. The list MUST be sorted by path in ascending
Unicode code point order. `manifest_sha256` is the SHA-256 of the RFC 8785 canonical bytes of `files`: the
identity of this version of the dataset.

## 5. Canonical bytes and signatures

Signed bytes: RFC 8785 (JCS) of the payload, UTF-8. Omit keys with no value rather than writing `null`.
Envelope: `{ "schema_version": "certifieddata.cdr.envelope.v1", "payload": {…}, "signatures": [ { "alg": "Ed25519", "key_id": "…", "value": "<base64url>" } ] }`.
v1 supports Ed25519 only. Verifiers SHOULD also accept a single `signature` object. At least one signature
MUST be valid under a trusted key. A `reviewed` record MUST carry two valid signatures from different keys.
A signature from a revoked key makes the record invalid.

## 6. Assurance levels

| Level | Means |
|---|---|
| `fingerprinted` | The issuer saw these exact bytes at this time. Nothing more. |
| `attested` | The submitter signed claims about the data; the issuer countersigns the fingerprint, not the claims. |
| `generated` | The issuer's own pipeline produced the files and recorded how. |
| `reviewed` | A named third party examined the claims and added their own signature. |

A verifier MUST show the level next to its result. An issuer MUST NOT use `generated` unless its own pipeline
produced the files.

## 7. What a record does not say

`does_not_attest` is required and MUST cover at least quality or fitness for purpose, fairness or absence of
bias, and legal compliance. Issuers MUST NOT describe a record as proof of compliance with any law or standard.
If differential privacy is recorded, the record MUST state `implemented`, any budgets as reported by the
accountant used, and `external_review` (`none`, `pending` or `completed`).

## 8. How to verify

1. Check the payload against the schema and the path and sorting rules.
2. Recompute `manifest_sha256`.
3. Canonicalize the payload and check each signature against the key named by `key_id`.
4. If you have the files, hash each one and compare.
5. Report `VALID`, `INVALID`, `DATASET_MISMATCH`, `UNKNOWN_KEY` or `MALFORMED`, with the assurance level.

A verifier MUST NOT rely on a server's "valid: true". Revocation is a separate, optional online check.

```bash
npx --package @certifieddata/verify cd-verify dataset.cdr.json --dir ./data
pip install certifieddata-verify && cdr-verify dataset.cdr.json --dir ./data
```

## 9. Croissant extension

[Croissant](https://docs.mlcommons.org/croissant/docs/croissant-spec-1.1.html) gives each `FileObject` a
`sha256`, but nothing signs it. CDR plugs in through Croissant's normal extension mechanism, with no changes
to Croissant itself:

- Add `"cdr": "https://certifieddata.io/ns/cdr#"` and `"cdr:envelope": {"@id": "cdr:envelope", "@type": "@json"}`
  to `@context`, and `https://certifieddata.io/spec/cdr/v1` to `conformsTo`.
- On the Dataset, `cdr:record` (`@type: cdr:CertifiedDatasetRecord`) carries `cdr:recordId`,
  `cdr:assuranceLevel`, `cdr:manifestSha256`, `cdr:keysUrl`, `cdr:verifyUrl` and `cdr:envelope`, the full
  signed envelope as a JSON literal.
- On each FileObject, `cdr:recordPath` names its entry in the record's `files`.
- Only the envelope is signed. A verifier MUST check that every `cdr:` copy, and each bound FileObject's
  `sha256` and `contentSize`, agree with it, and report FileObjects without `cdr:recordPath` as unbound.

[`vectors/data/croissant.json`](vectors/data/croissant.json) is a complete example; it passes
`mlcroissant validate`.

## 10. Test vectors

See [`vectors/README.md`](vectors/README.md). Made-up data, signed with a published test key.

## 11. Versioning

Published versions don't change. New optional fields go into minor versions. Old versions stay verifiable.

Feedback: GitHub issues, or https://certifieddata.io/contact.
