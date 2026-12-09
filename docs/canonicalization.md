# Payload canonicalization

Before a payload is signed or verified it is turned into one exact byte sequence, so that any two
implementations get the same bytes from the same JSON.

CertifiedData uses **[RFC 8785, the JSON Canonicalization Scheme (JCS)](https://www.rfc-editor.org/rfc/rfc8785)**,
encoded as UTF-8. This is what production signs with (`canonicalize` on npm in the issuing service) and what
every CertifiedData verifier checks against.

```
canonical_bytes = UTF8( JCS(payload) )
signature       = Ed25519_sign(private_key, canonical_bytes)
```

In short, JCS:

- sorts object keys by their UTF-16 code units, at every level;
- writes no whitespace;
- writes numbers the way ECMAScript does (`1e21`, `0.1`, no trailing zeros), which is where hand-rolled
  "sorted keys" code most often goes wrong;
- escapes strings minimally.

Leave out a key rather than writing `null` if it has no value. A `null` that is present is signed like any
other value.

## Libraries

| Language | Library |
|---|---|
| JavaScript / TypeScript | [`canonicalize`](https://www.npmjs.com/package/canonicalize), or `canonicalize()` from [`@certifieddata/verify`](https://www.npmjs.com/package/@certifieddata/verify) |
| Python | [`rfc8785`](https://pypi.org/project/rfc8785/), used by [`certifieddata-verify`](../python/certifieddata-verify/) |
| Go | `github.com/gowebpki/jcs` |
| Java | `io.github.erdtman:java-json-canonicalization` |

```ts
import canonicalize from "canonicalize";
const bytes = Buffer.from(canonicalize(payload)!, "utf8");
```

```python
import rfc8785
data = rfc8785.dumps(payload)  # bytes
```

## Earlier documentation

Earlier versions of this page described `json-stable-stringify` and Python's `json.dumps(sort_keys=True)`.
For most payloads those give the same bytes as JCS, but not for every number or string, so they are not a
safe way to verify. Use a JCS library.

## Test it

The [CDR v1 test vectors](https://certifieddata.io/spec/cdr/v1#test-vectors) include
`canonical-payload.txt`, the exact bytes that were signed for `valid.cdr.json`. If your implementation
reproduces that file byte for byte, it canonicalizes correctly.
