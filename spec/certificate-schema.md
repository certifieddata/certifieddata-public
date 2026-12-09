# Certificate Payload Schema

CertifiedData.io certificates are structured records, not PDFs. The certificate payload is a JSON object that is canonicalized and signed with Ed25519.

## Active schema version

```
cert.v2
```

## Deprecated versions

| Version | Status | Notes |
|---|---|---|
| `cert.v1` | Deprecated | Still valid for verification; no longer issued |
| `cert.v2` | Active | Current issuance version |

## Payload fields (cert.v2)

The normative list is the `cert.v2` JSON Schema used by the issuing service. The main fields:

| Field | Type | Description |
|---|---|---|
| `schema_version` | string | `"cert.v2"` |
| `certificate_id` | UUID string | Unique certificate identifier |
| `certificate_type` | string | `GENESIS` (we generated the data), `REPLICA` (a synthetic replica we generated from a source), or `MANIFEST` (fingerprints of files you sent, nothing more) |
| `issued_at` | ISO-8601 string | Issuance time, as stated by the issuer |
| `issuer` | object | `name` (`"Certified Data LLC"`), `environment`, `signing_key_id`, `signature_alg` |
| `subject` | object | What the certificate is about, e.g. `dataset_name` |
| `artifact_hash` | hex string | SHA-256 of the certified artifact |
| `artifact_bytes` | integer | Byte length the hash covers (newer certificates) |
| `artifact_filename`, `artifact_mime_type` | string | The certified file |
| `hash_method` | string | `"SHA-256"` |
| `hashes` | object | `certificate_payload_sha256`, and for multi-file artifacts `datasets` with a `sha256` and `size_bytes` per file |
| `inner_artifacts` | object | Hashes of files inside a ZIP artifact |
| `certification_scope` | string | One sentence on what the certificate covers |
| `hashing_methodology_version` | string | `"artifact-hash.v1"` |
| `artifacts` | object | `verification_url` (the public verify page) and the PDF location |
| `provenance` | object | Audit-vault retention and entry ids |
| `genesis` / `replica` / `manifest` | object | Type-specific details, e.g. `manifest.manifest_mode` |

Older certificates may lack some newer fields. Always verify against the signed bytes, not against this table.

## Example (a live MANIFEST certificate, abridged)

```json
{
  "schema_version": "cert.v2",
  "certificate_id": "d6da041f-a70c-4945-93b7-dff1e42a00d0",
  "certificate_type": "MANIFEST",
  "issued_at": "2026-09-07T00:31:13.652Z",
  "issuer": { "name": "Certified Data LLC", "environment": "production",
              "signing_key_id": "ed25519-prod-2025-02", "signature_alg": "Ed25519" },
  "artifact_hash": "cc437f2cc9e2e58fc22a9c88bd33c001305006aadcebf9af2eb7d9bfb0b34e0e",
  "hash_method": "SHA-256",
  "artifacts": { "verification_url": "https://certifieddata.io/verify/d6da041f-a70c-4945-93b7-dff1e42a00d0" },
  "certification_scope": "This certificate covers the delivered ZIP artifact and the listed inner files.",
  "hashing_methodology_version": "artifact-hash.v1"
}
```

## Canonicalization

The signature covers the [RFC 8785 (JCS)](https://www.rfc-editor.org/rfc/rfc8785) canonical UTF-8 bytes of
the payload. See [canonicalization](../docs/canonicalization.md). `@certifieddata/verify` and
`certifieddata-verify` (Python) handle this for you.

## Envelope structure

The full signed envelope returned by `GET /api/certificates/:id/signed-payload` (also `GET /api/cert/:id/manifest`):

```json
{
  "schema_version": "certifieddata.manifest.v1",
  "payload": { ... },
  "signature": {
    "alg": "Ed25519",
    "key_id": "ed25519-prod-2025-02",
    "value": "<base64url signature>"
  }
}
```

## Extension policy

Fields not listed above may appear in `metadata`. Third-party integrations should treat unknown top-level fields as optional. The `schema_version` field is the canonical way to detect capability.

## Dataset records

For datasets, the open [Certified Dataset Record (CDR) v1](cdr-v1/README.md) builds on this format with a sorted
file list, a manifest hash, assurance levels and a required list of what the record does not prove.
