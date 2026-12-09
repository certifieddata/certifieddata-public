#!/usr/bin/env node
/**
 * CertifiedData.io Certificate Verification — standalone CI script
 *
 * Fetches a certificate manifest from certifieddata.io, resolves the signing key,
 * and independently verifies the Ed25519 signature.
 *
 * Exits 0 if verified, 1 if verification fails.
 *
 * Usage:
 *   CERTIFIEDDATA_CERT_ID=<cert-id> node verify.mjs
 *
 * Optional env vars:
 *   CERTIFIEDDATA_BASE_URL       — defaults to https://certifieddata.io
 *   CERTIFIEDDATA_EXPECTED_KEY_ID — if set, asserts the signing key_id matches
 */

const certId = process.env.CERTIFIEDDATA_CERT_ID;
const baseUrl = (process.env.CERTIFIEDDATA_BASE_URL ?? "https://certifieddata.io").replace(/\/$/, "");
const expectedKeyId = process.env.CERTIFIEDDATA_EXPECTED_KEY_ID;

if (!certId) {
  console.error("Error: CERTIFIEDDATA_CERT_ID is required");
  process.exit(1);
}

// ── Canonicalization: RFC 8785 (JCS), exactly what the server signs ─────────
// JSON.stringify already serializes numbers and strings the way JCS requires;
// JCS adds sorted keys (UTF-16 code-unit order, JavaScript's default sort) and no whitespace.
function jcs(value) {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return "[" + value.map((v) => (v === undefined ? "null" : jcs(v))).join(",") + "]";
  return "{" + Object.keys(value).sort()
    .filter((k) => value[k] !== undefined)
    .map((k) => JSON.stringify(k) + ":" + jcs(value[k]))
    .join(",") + "}";
}

async function stableStringify(obj) {
  return jcs(obj);
}

// ── Ed25519 verification ─────────────────────────────────────────────────────
import crypto from "node:crypto";

function normalizePem(pem) {
  return pem.replace(/\\n/g, "\n")
    .replace(/(-----BEGIN [A-Z ]+-----)\s+/g, "$1\n")
    .replace(/\s+(-----END [A-Z ]+-----)/g, "\n$1")
    .trim();
}

function verifySignature(payloadBytes, signatureB64, publicKeyPem) {
  const key = crypto.createPublicKey(normalizePem(publicKeyPem));
  const sig = Buffer.from(signatureB64, "base64");
  return crypto.verify(null, payloadBytes, key, sig);
}

// ── Main ────────────────────────────────────────────────────────────────────
console.log(`[certifieddata-verify] cert_id : ${certId}`);
console.log(`[certifieddata-verify] base_url: ${baseUrl}`);

const [manifestRes, keysRes] = await Promise.all([
  fetch(`${baseUrl}/api/cert/${certId}/manifest`, {
    headers: { Accept: "application/certifieddata.manifest+json" },
  }),
  fetch(`${baseUrl}/.well-known/signing-keys.json`),
]);

if (!manifestRes.ok) {
  console.error(`[certifieddata-verify] FAIL: manifest fetch returned HTTP ${manifestRes.status}`);
  process.exit(1);
}
if (!keysRes.ok) {
  console.error(`[certifieddata-verify] FAIL: signing-keys fetch returned HTTP ${keysRes.status}`);
  process.exit(1);
}

const envelope = await manifestRes.json();
const keysBody = await keysRes.json();

const { signature, payload } = envelope;
const { alg, key_id, value: signatureB64 } = signature ?? {};

console.log(`[certifieddata-verify] alg    : ${alg}`);
console.log(`[certifieddata-verify] key_id : ${key_id}`);

if (alg !== "Ed25519") {
  console.error(`[certifieddata-verify] FAIL: alg "${alg}" is not independently verifiable`);
  process.exit(1);
}

if (expectedKeyId && key_id !== expectedKeyId) {
  console.error(`[certifieddata-verify] FAIL: key_id "${key_id}" does not match expected "${expectedKeyId}"`);
  process.exit(1);
}

const key = keysBody.keys?.find((k) => k.key_id === key_id);
if (!key) {
  console.error(`[certifieddata-verify] FAIL: no public key found for key_id "${key_id}"`);
  console.error(`[certifieddata-verify] Available keys: ${keysBody.keys?.map((k) => k.key_id).join(", ")}`);
  process.exit(1);
}

// signing-keys.v1 lists revoked keys in a top-level "revoked" array; older
// documents used a per-key "status". Either one marks the key unusable.
const revokedIds = (keysBody.revoked ?? []).map((r) => (typeof r === "string" ? r : r?.key_id));
if (key.revoked_at || revokedIds.includes(key_id) || (key.status && key.status !== "active")) {
  console.error(`[certifieddata-verify] FAIL: signing key "${key_id}" is revoked or inactive`);
  process.exit(1);
}

const canonical = await stableStringify(payload);
const payloadBytes = Buffer.from(canonical, "utf8");
const ok = verifySignature(payloadBytes, signatureB64, key.public_key_pem);

if (!ok) {
  console.error("[certifieddata-verify] FAIL: Ed25519 signature verification failed");
  process.exit(1);
}

console.log(`[certifieddata-verify] ✓ VERIFIED — cert_id=${certId} key_id=${key_id}`);
process.exit(0);
