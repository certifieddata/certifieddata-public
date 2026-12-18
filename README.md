# certifieddata-public

## Direction: agent acquisition and independent verification

The public toolkit supports agent and human adoption through discoverable APIs, reproducible integrations and free independent verification. Roadmap: link the existing SDK, OpenAPI, conformance vectors and examples; distinguish local verification, hosted issuance, demo and production capabilities. Open formats should support independent implementers rather than require a single hosted issuer. See [agent commerce SDK](https://github.com/certifieddata/certifieddata-agent-commerce-public).


Developer toolkit for [CertifiedData.io](https://certifieddata.io): detect PII locally, certify data, and verify certificates independently, with no account needed to verify.

## Start here

| I want to... | Go to |
|---|---|
| Certify a file or manifest in CI | the [CertifiedData Certify GitHub Action](https://github.com/certifieddata/certifieddata-manifest-examples) (`uses: certifieddata/certifieddata-manifest-examples@v1`) |
| Verify a certificate in the browser | the [public verifier](https://certifieddata.io/verify) |
| Verify a certificate offline | `npx --package @certifieddata/verify cd-verify <certificate-id>` (see [Verify a certificate](#verify-a-certificate)) |
| Try it free | [First dataset certificate free, public verification free, 3 notarizations, Evidence Gap Check](https://certifieddata.io/pricing) |
| Read the docs | [`docs/`](docs/) in this repo and the [OpenAPI spec](https://certifieddata.io/openapi.json) |
| Map the EU AI Act to evidence | [certifieddata-eu-ai-act-mapping](https://github.com/certifieddata/certifieddata-eu-ai-act-mapping) |
| Follow AI governance news | [Synthetic Data News](https://syntheticdatanews.com) and its [EU AI Act guide](https://syntheticdatanews.com/ai-governance/eu-ai-act) |
| Get audit-ready evidence for one AI workflow | the [Evidence Pack](https://certifieddata.io/evidence-pack) ($2,500 fixed fee) |

Certify a file in a workflow in three lines. The Action is [available on GitHub Marketplace](https://github.com/marketplace/actions/certifieddata-certify).

[![Available on GitHub Marketplace](https://img.shields.io/badge/GitHub%20Marketplace-CertifiedData%20Certify-blue?logo=github)](https://github.com/marketplace/actions/certifieddata-certify)

```yaml
- uses: certifieddata/certifieddata-manifest-examples@v1
  id: certify
  with:
    file: manifest.json
```

The step outputs `certificate-id` and `verify-url`. A certificate is cryptographic evidence of content and time, not a regulatory certification.

### Pricing at a glance

Full details on [certifieddata.io/pricing](https://certifieddata.io/pricing).

* **Free:** first dataset certificate, public verification, 3 notarizations, Evidence Gap Check
* **Pay as you go:** $99 per additional certificate; $5 per notarization (5 for $15)
* **Evidence Pack:** $2,500 fixed fee, delivered in 10 business days for one AI decision workflow
* **Implementation Sprint:** $12,500 fixed fee, about 30 days, one workflow
* **Evidence Ledger:** $499 per month

---

## Detect, hand off, verify

```bash
# 1. Detect PII locally (no network)
npx @certifieddata/cli pii-scan ./customers.csv --emit-handoff --output-handoff handoff.json

# 2. Hand off to the certified-synthetic workflow
#    (opens a browser — no file contents are uploaded by this CLI)
npx @certifieddata/cli generate --handoff handoff.json

# 3. Verify the resulting certificate bundle, fully offline
npx @certifieddata/cli verify ./certificate-bundle.zip
```

Independent Ed25519 verification — no API key required, no server trust required.

---

## Packages

| Package | Install | Description |
|---------|---------|-------------|
| [`@certifieddata/cli`](packages/cli/) | `npm i -g @certifieddata/cli` | Unified CLI — `pii-scan`, `generate` (handoff), `verify` |
| [`@certifieddata/verify`](https://github.com/certifieddata/verify) | `npm i @certifieddata/verify` | The reference verifier: certificates, receipts, Certified Dataset Records, Croissant files, offline bundles. Lives in its own repo. |
| [`certifieddata-verify`](python/certifieddata-verify/) (Python) | `pip install certifieddata-verify` | Python twin of the verifier: CDR v1, Croissant, manifests |
| [`@certifieddata/sdk`](packages/sdk/) | `npm i @certifieddata/sdk` | Fetch + verify in one call |
| [`@certifieddata/schema-gen`](packages/schema-gen/) | `npm i @certifieddata/schema-gen` | Dataset manifest scaffolding CLI |
| [`@certifieddata/pii-scan`](packages/pii-scan/) | `npx @certifieddata/pii-scan <file>` | Scan CSV/JSON for PII patterns before synthetic generation. Local-only — no network calls. Now supports SARIF 2.1.0 output and sanitized handoff artifacts. |

---

## Verify a certificate

```ts
import { CertifiedDataClient } from "@certifieddata/sdk";

const { result } = await new CertifiedDataClient().fetchAndVerify("CERT_ID");
console.log(result);
// { verified: true, alg: "Ed25519", key_id: "ed25519-prod-2025-02" }
```

Or with just `@certifieddata/verify` and your own fetch:

```ts
import { verifyManifest } from "@certifieddata/verify";

const envelope = await fetch("https://certifieddata.io/api/cert/CERT_ID/manifest", {
  headers: { Accept: "application/certifieddata.manifest+json" },
}).then(r => r.json());

const { keys } = await fetch("https://certifieddata.io/.well-known/signing-keys.json").then(r => r.json());
const key = keys.find(k => k.key_id === envelope.signature.key_id);

const result = await verifyManifest(envelope, key.public_key_pem);
```

---

## Python

```bash
pip install cryptography requests
CERTIFIEDDATA_CERT_ID=<cert-id> python examples/python-verify/verify.py
```

See [`examples/python-verify/`](examples/python-verify/) for library usage and Jupyter notebook examples.

---

## CI/CD

Add certificate verification to a GitHub Actions pipeline before using a synthetic dataset:

```yaml
- name: Verify CertifiedData Certificate
  env:
    CERTIFIEDDATA_CERT_ID: ${{ secrets.CERTIFIEDDATA_CERT_ID }}
  run: |
    curl -fsSL https://raw.githubusercontent.com/certifieddata/certifieddata-public/main/examples/ci-verify/verify.mjs -o verify.mjs
    node verify.mjs
```

Full workflow template: [`examples/ci-verify/verify-synthetic-data.yml`](examples/ci-verify/verify-synthetic-data.yml)

---

## How it works

Certificates are signed with an Ed25519 private key held by CertifiedData.io infrastructure.
The public key is published at `https://certifieddata.io/.well-known/signing-keys.json`.

**Signing input:** RFC 8785 (JCS) canonical JSON of `payload` → UTF-8 bytes ([details](docs/canonicalization.md))

Verification is fully offline once you have the manifest envelope and public key.

---

## API endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /api/cert/:id/manifest` | Signed manifest envelope (`application/certifieddata.manifest+json`) |
| `GET /verify/:id/status` | Server-side verification status (JSON) |
| `GET /.well-known/signing-keys.json` | Active Ed25519 public keys |

OpenAPI spec: [`openapi/openapi.yaml`](openapi/openapi.yaml)

---

## Test fixtures

[`examples/fixtures/`](examples/fixtures/) includes a test keypair and five pre-signed manifests
(valid, tampered, bad signature, missing fields, wrong algorithm) for running examples offline.

```bash
git clone https://github.com/certifieddata/certifieddata-public.git
cd certifieddata-public && pnpm install && pnpm build
cd examples/node-verify && node index.mjs valid
```

---

## Workflow

These packages cover three points in the synthetic data lifecycle:

1. **Scan for PII** — `@certifieddata/pii-scan` flags likely personal data
   and can emit a sanitized handoff summary or SARIF findings for CI.
2. **Generate certified synthetic data** — `@certifieddata/cli generate`
   opens the hosted generation workflow in a browser with a sanitized
   handoff. **No file contents leave your machine through this CLI.** To
   complete generation, sign in on the web or use the documented public
   API directly with your API key.
3. **Verify the certificate** — `@certifieddata/verify` /
   `@certifieddata/sdk` / `@certifieddata/cli verify` confirm the artifact
   independently, including offline verification of an unpacked or zipped
   bundle.

Each step is independent. You do not need a CertifiedData account to verify a certificate.
Verification works offline once you have the manifest envelope and public key.

See [`docs/pricing.md`](docs/pricing.md) for the local vs. hosted boundary
and [`docs/compliance.md`](docs/compliance.md) for a compliance crosswalk.

---

## Security

Report vulnerabilities through GitHub private vulnerability reporting (Security tab → "Report a vulnerability") or the contact form at https://certifieddata.io/contact (choose "Security") — see [SECURITY.md](SECURITY.md).

---

## License

MIT — see [LICENSE](LICENSE).
