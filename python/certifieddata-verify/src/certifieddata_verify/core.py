"""Certified Dataset Record v1, Croissant binding and manifest verification.

Mirrors @certifieddata/verify 0.2.0 (src/cdr.ts, src/croissant.ts, src/manifest.ts).
Verdicts are always computed locally; nothing a server says is trusted.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import urllib.request
from datetime import datetime
from typing import Any, Dict, List, Optional

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

CDR_PAYLOAD_VERSION = "certifieddata.cdr.v1"
CDR_ENVELOPE_VERSION = "certifieddata.cdr.envelope.v1"
CDR_NS = "https://certifieddata.io/ns/cdr#"
ASSURANCE_LEVELS = ("fingerprinted", "attested", "generated", "reviewed")
DEFAULT_KEYS_URL = "https://certifieddata.io/.well-known/signing-keys.json"

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


# ── primitives ────────────────────────────────────────────────────────────
def canonical_bytes(value: Any) -> bytes:
    """RFC 8785 (JCS) canonical UTF-8 bytes: exactly what CertifiedData signs."""
    return rfc8785.dumps(value)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_manifest_sha256(files: List[Dict[str, Any]]) -> str:
    return sha256_hex(canonical_bytes(files))


def _b64decode_any(s: str) -> bytes:
    s = s.strip()
    s = s.replace("-", "+").replace("_", "/")
    return base64.b64decode(s + "=" * (-len(s) % 4))


def _public_key(material: str) -> Ed25519PublicKey:
    m = material.replace("\\n", "\n").strip()
    if "BEGIN PUBLIC KEY" in m:
        key = load_pem_public_key(m.encode())
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError("public key is not Ed25519")
        return key
    raw = _b64decode_any(m)
    return Ed25519PublicKey.from_public_bytes(raw)


def verify_ed25519(message: bytes, signature: str, public_key: str) -> bool:
    try:
        _public_key(public_key).verify(_b64decode_any(signature), message)
        return True
    except InvalidSignature:
        return False


# ── key scope ─────────────────────────────────────────────────────────────
# Mirrors the npm verifier (src/keys.ts). A key id starting with "cdm-evidence-"
# (case-insensitive) may sign only the CDM products and an explicit `products`
# list cannot widen it. Any other key may sign the products it lists, or the core
# products when it lists none.
CDM_EVIDENCE_KEY_ID_PREFIX = "cdm-evidence-"
CORE_SIGNING_KEY_PRODUCTS = ("certificates", "decisions", "datasets")
CDM_EVIDENCE_KEY_PRODUCTS = ("portable_evidence", "cdm_receipts", "cdm_dataset_records")


def is_cdm_evidence_key_id(key_id: Optional[str]) -> bool:
    return (key_id or "").strip().lower().startswith(CDM_EVIDENCE_KEY_ID_PREFIX)


def products_for_key(key: Dict[str, Any]) -> List[str]:
    """Products a registry key may sign."""
    if is_cdm_evidence_key_id(key.get("key_id")):
        return list(CDM_EVIDENCE_KEY_PRODUCTS)
    products = key.get("products")
    if isinstance(products, list) and len(products) > 0:
        return list(products)
    return list(CORE_SIGNING_KEY_PRODUCTS)


def key_may_sign(key: Dict[str, Any], product: str) -> bool:
    return product in products_for_key(key)


# ── keys ──────────────────────────────────────────────────────────────────
def load_keys(source: Optional[str] = None) -> Dict[str, Any]:
    """Load a signing-keys document from a file path or URL (default: CertifiedData's published keys).

    Accepts the published signing-keys.v1 shape (public_key_pem / public_key_raw_b64url)
    and the verifier's own (public_key). Revoked keys are kept and flagged.
    """
    src = source or DEFAULT_KEYS_URL
    if re.match(r"^https?://", src):
        req = urllib.request.Request(src, headers={"User-Agent": "certifieddata-verify-python/0.3.4", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 - fixed https URL or user-supplied
            raw = json.loads(r.read().decode("utf-8"))
    else:
        try:
            with open(src, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except FileNotFoundError:
            raise ValueError(f"keys file not found: {src}. Pass --keys with the path to the issuer's public keys file (for example mykey.keys.json).") from None
    keys = []
    # Same rule as the npm verifier: a key listed under retired or revoked is no longer trusted.
    via = {}
    for field_name in ("retired", "revoked"):  # revoked wins if a key is in both
        for k in raw.get(field_name, []) or []:
            via[k.get("key_id") if isinstance(k, dict) else k] = field_name
    for k in raw.get("keys", []) or []:
        material = k.get("public_key") or k.get("public_key_pem") or k.get("public_key_raw_b64url")
        if not material or not k.get("key_id"):
            continue
        keys.append({
            "key_id": k["key_id"],
            "algorithm": str(k.get("algorithm", "ed25519")).lower(),
            "public_key": material,
            "revoked_at": k.get("revoked_at") or (f"listed in {via[k['key_id']]}[]" if k["key_id"] in via else None),
            "revoked_via": "revoked" if k.get("revoked_at") else via.get(k["key_id"]),
            **({"products": [p for p in k["products"] if isinstance(p, str)]} if isinstance(k.get("products"), list) else {}),
        })
    return {"issuer": raw.get("issuer"), "keys": keys}


# ── CDR v1 ────────────────────────────────────────────────────────────────
def is_cdr(doc: Any) -> bool:
    if not isinstance(doc, dict):
        return False
    if doc.get("schema_version") == CDR_ENVELOPE_VERSION:
        return True
    p = doc.get("payload")
    return isinstance(p, dict) and p.get("schema_version") == CDR_PAYLOAD_VERSION


def _envelope(doc: Dict[str, Any]) -> Dict[str, Any]:
    sigs = doc.get("signatures")
    if not isinstance(sigs, list) and isinstance(doc.get("signature"), dict):
        sigs = [doc["signature"]]
    return {"payload": doc.get("payload"), "signatures": sigs if isinstance(sigs, list) else []}


def _is_str(v: Any) -> bool:
    return isinstance(v, str) and len(v) > 0


def _strings(v: Any, out: List[str]) -> List[str]:
    if isinstance(v, str):
        out.append(v)
    elif isinstance(v, list):
        for x in v:
            _strings(x, out)
    elif isinstance(v, dict):
        for x in v.values():
            _strings(x, out)
    return out


def _is_datetime(s: str) -> bool:
    try:
        datetime.fromisoformat(s.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def _utf16_key(s: str) -> List[int]:
    # JavaScript string comparison order (UTF-16 code units), as the reference verifier uses.
    b = s.encode("utf-16-be")
    return [int.from_bytes(b[i:i + 2], "big") for i in range(0, len(b), 2)]


def validate_cdr_payload(p: Any) -> List[str]:
    errs: List[str] = []
    if not isinstance(p, dict):
        return ["payload is not an object"]
    if p.get("schema_version") != CDR_PAYLOAD_VERSION:
        errs.append(f"schema_version must be {CDR_PAYLOAD_VERSION}")
    if not _is_str(p.get("record_id")) or not _UUID.match(p["record_id"]):
        errs.append("record_id must be a lowercase UUID")
    if not _is_str(p.get("issued_at")) or not _is_datetime(p["issued_at"]):
        errs.append("issued_at must be an ISO 8601 date-time")
    iss = p.get("issuer")
    if not isinstance(iss, dict) or not _is_str(iss.get("name")) or not _is_str(iss.get("keys_url")):
        errs.append("issuer.name and issuer.keys_url are required")
    if p.get("assurance_level") not in ASSURANCE_LEVELS:
        errs.append("assurance_level must be one of " + ", ".join(ASSURANCE_LEVELS))
    ds = p.get("dataset")
    if not isinstance(ds, dict) or not _is_str(ds.get("name")) or not _is_str(ds.get("version")):
        errs.append("dataset.name and dataset.version are required")
    files = p.get("files")
    if not isinstance(files, list) or not files:
        errs.append("files must be a non-empty array")
    else:
        prev = None
        for f in files:
            path = f.get("path") if isinstance(f, dict) else None
            if not _is_str(path):
                errs.append("every file needs a path")
                continue
            if path.startswith("/") or "\\" in path or ".." in path.split("/"):
                errs.append(f"unsafe path: {path}")
            if not _is_str(f.get("sha256")) or not _HEX64.match(f["sha256"]):
                errs.append(f"{path}: sha256 must be 64 lowercase hex characters")
            sb = f.get("size_bytes")
            if not isinstance(sb, int) or isinstance(sb, bool) or sb < 0:
                errs.append(f"{path}: size_bytes must be a non-negative integer")
            if prev is not None and not (_utf16_key(prev) < _utf16_key(path)):
                errs.append(f"files must be sorted by path with no duplicates ({prev} then {path})")
            prev = path
    if not _is_str(p.get("manifest_sha256")) or not _HEX64.match(p["manifest_sha256"]):
        errs.append("manifest_sha256 must be 64 lowercase hex characters")
    for k in ("attests", "does_not_attest"):
        v = p.get(k)
        if not isinstance(v, list) or not v or not all(_is_str(x) for x in v):
            errs.append(f"{k} must be a non-empty list of sentences")
    dp = (p.get("privacy") or {}).get("differential_privacy") if isinstance(p.get("privacy"), dict) else None
    if isinstance(dp, dict):
        if not isinstance(dp.get("implemented"), bool):
            errs.append("privacy.differential_privacy.implemented is required")
        if str(dp.get("external_review")) not in ("none", "pending", "completed"):
            errs.append("privacy.differential_privacy.external_review must be none, pending or completed")
    if any(_EMAIL.search(s) for s in _strings(p, [])):
        errs.append("payload must not contain email addresses")
    return errs


def _result(verdict: str, reason: str, p: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = p if isinstance(p, dict) else {}
    ds = p.get("dataset") if isinstance(p.get("dataset"), dict) else None
    return {
        "verdict": verdict,
        "record_id": p.get("record_id"),
        "assurance_level": p.get("assurance_level"),
        "issuer": (p.get("issuer") or {}).get("name") if isinstance(p.get("issuer"), dict) else None,
        "issued_at": p.get("issued_at"),
        "dataset": f"{ds.get('name')}@{ds.get('version')}" if ds else None,
        "manifest_sha256": p.get("manifest_sha256"),
        "valid_signers": [],
        "checks": [],
        "reason": reason,
    }


def _list_folder(root: str) -> List[str]:
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
        for n in files:
            if not n.startswith("."):
                out.append(os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/"))
    return sorted(out)


def verify_cdr(doc: Any, keys: Dict[str, Any], dir: Optional[str] = None,
               extra_keys: Optional[List[Dict[str, Any]]] = None, strict: bool = False,
               ignore: Optional[List[str]] = None) -> Dict[str, Any]:
    """Verify a CDR v1 record. Returns a dict with ``verdict`` in
    VALID, INVALID, UNKNOWN_KEY, DATASET_MISMATCH or MALFORMED."""
    if not is_cdr(doc):
        return _result("MALFORMED", "not a Certified Dataset Record")
    env = _envelope(doc)
    p = env["payload"]
    out = _result("VALID", "", p)
    checks = out["checks"]

    problems = validate_cdr_payload(p)
    checks.append({"name": "schema", "result": "fail" if problems else "pass", **({"detail": "; ".join(problems)} if problems else {})})
    if problems:
        out.update(verdict="MALFORMED", reason=problems[0])
        return out

    computed = compute_manifest_sha256(p["files"])
    manifest_ok = computed == p["manifest_sha256"]
    checks.append({"name": "manifest_sha256", "result": "pass" if manifest_ok else "fail", **({} if manifest_ok else {"detail": f"computed {computed}"})})

    if not env["signatures"]:
        out.update(verdict="MALFORMED", reason="no signatures")
        return out
    message = canonical_bytes(p)
    all_keys = list(keys.get("keys", []))
    for d in extra_keys or []:
        all_keys += d.get("keys", [])
    bad = False
    unknown = 0
    for s in env["signatures"]:
        name = f"signature {s.get('key_id', '(no key_id)') if isinstance(s, dict) else '(no key_id)'}"
        if not isinstance(s, dict) or s.get("alg") != "Ed25519" or not _is_str(s.get("value")) or not _is_str(s.get("key_id")):
            checks.append({"name": name, "result": "fail", "detail": "only Ed25519 signatures with key_id and value are accepted"})
            bad = True
            continue
        key = next((k for k in all_keys if k["key_id"] == s["key_id"]), None)
        if key is None:
            checks.append({"name": name, "result": "skipped", "detail": "key not in any keys document supplied"})
            unknown += 1
            continue
        if key.get("revoked_at"):
            checks.append({"name": name, "result": "fail", "detail": revoked_detail(key)})
            bad = True
            continue
        if key.get("algorithm", "ed25519") != "ed25519":
            checks.append({"name": name, "result": "fail", "detail": f"key algorithm {key['algorithm']}"})
            bad = True
            continue
        if not key_may_sign(key, "datasets") and not key_may_sign(key, "cdm_dataset_records"):
            checks.append({"name": name, "result": "fail", "detail": f"key {s['key_id']} is not scoped for dataset records"})
            bad = True
            continue
        try:
            ok = verify_ed25519(message, s["value"], key["public_key"])
        except Exception as e:  # malformed key or signature encoding
            checks.append({"name": name, "result": "fail", "detail": str(e)})
            bad = True
            continue
        checks.append({"name": name, "result": "pass" if ok else "fail"})
        if ok:
            out["valid_signers"].append(s["key_id"])
        else:
            bad = True

    mismatch = False
    if dir:
        root = os.path.realpath(dir)
        for f in p["files"]:
            full = os.path.realpath(os.path.join(root, *f["path"].split("/")))
            if not full.startswith(root + os.sep):
                checks.append({"name": f"file {f['path']}", "result": "fail", "detail": "path escapes the folder"})
                mismatch = True
                continue
            try:
                with open(full, "rb") as fh:
                    data = fh.read()
            except OSError:
                checks.append({"name": f"file {f['path']}", "result": "fail", "detail": "missing"})
                mismatch = True
                continue
            h = sha256_hex(data)
            ok = h == f["sha256"] and len(data) == f["size_bytes"]
            checks.append({"name": f"file {f['path']}", "result": "pass" if ok else "fail", **({} if ok else {"detail": f"sha256 {h}, {len(data)} bytes"})})
            mismatch = mismatch or not ok
        listed = {f["path"] for f in p["files"]}
        skip = {os.path.realpath(x) for x in (ignore or [])}
        out["unlisted_files"] = [r for r in _list_folder(root) if r not in listed and not r.endswith(".cdr.json")
                                 and os.path.realpath(os.path.join(root, *r.split("/"))) not in skip]
        if out["unlisted_files"] and strict:
            checks.append({"name": "unlisted files", "result": "fail", "detail": "not in the record: " + ", ".join(out["unlisted_files"])})
            mismatch = True
    else:
        checks.append({"name": "files", "result": "skipped", "detail": "no folder given; only the record was checked"})

    if bad or not manifest_ok:
        out.update(verdict="INVALID", reason="manifest_sha256 does not match the file list" if not manifest_ok else "a signature did not verify")
    elif not out["valid_signers"]:
        out.update(verdict="UNKNOWN_KEY", reason="no signature from a known key" if unknown else "no valid signature")
    elif p["assurance_level"] == "reviewed" and len(out["valid_signers"]) < 2:
        out.update(verdict="UNKNOWN_KEY", reason="a reviewed record needs a second, reviewer signature from a key you supplied")
    elif mismatch:
        only_extra = all(c["result"] != "fail" or c["name"] == "unlisted files" for c in checks)
        out.update(verdict="DATASET_MISMATCH", reason="the folder has files the record does not list (--strict)" if only_extra else "one or more files do not match the record")
    else:
        out.update(verdict="VALID", reason="signature, manifest and every listed file match" if dir else "signature and manifest match (files not checked)")
    return out


# ── Croissant binding ─────────────────────────────────────────────────────
def _prop(obj: Any, local: str) -> Any:
    if not isinstance(obj, dict):
        return None
    v = obj.get(f"cdr:{local}")
    return v if v is not None else obj.get(CDR_NS + local)


def is_croissant_with_cdr(doc: Any) -> bool:
    return isinstance(doc, dict) and "@context" in doc and bool(_prop(doc, "record"))


def extract_cdr_from_croissant(doc: Dict[str, Any]) -> Dict[str, Any]:
    env = _prop(_prop(doc, "record"), "envelope")
    if isinstance(env, dict) and "@value" in env:
        env = env["@value"]
    if isinstance(env, str):
        env = json.loads(env)
    if not is_cdr(env):
        raise ValueError("cdr:record has no signed cdr:envelope")
    return env


def verify_croissant(doc: Any, keys: Dict[str, Any], dir: Optional[str] = None,
                     extra_keys: Optional[List[Dict[str, Any]]] = None, strict: bool = False,
                     ignore: Optional[List[str]] = None) -> Dict[str, Any]:
    """Verify a Croissant file carrying ``cdr:record``: the signed record, then
    that every bound FileObject's sha256 and contentSize agree with it."""
    try:
        env = extract_cdr_from_croissant(doc)
    except Exception as e:  # noqa: BLE001
        r = _result("MALFORMED", str(e))
        r["croissant"] = {"bound_files": [], "unbound_files": []}
        return r
    result = verify_cdr(env, keys, dir=dir, extra_keys=extra_keys, strict=strict, ignore=ignore)
    result["croissant"] = {"bound_files": [], "unbound_files": []}
    p = env["payload"]
    rec = _prop(doc, "record")
    checks = []
    for local, expected in (("recordId", p.get("record_id")), ("manifestSha256", p.get("manifest_sha256")), ("assuranceLevel", p.get("assurance_level"))):
        v = _prop(rec, local)
        if v is None:
            continue
        checks.append({"name": f"croissant cdr:{local}", "result": "pass" if v == expected else "fail",
                       **({} if v == expected else {"detail": f"Croissant says {v}, record says {expected}"})})
    by_path = {f["path"]: f for f in p.get("files", [])}
    for fo in doc.get("distribution", []) if isinstance(doc.get("distribution"), list) else []:
        ident = str(fo.get("@id") or fo.get("name") or "(unnamed)")
        rp = _prop(fo, "recordPath")
        if not isinstance(rp, str):
            result["croissant"]["unbound_files"].append(ident)
            continue
        f = by_path.get(rp)
        if f is None:
            checks.append({"name": f"croissant {ident}", "result": "fail", "detail": f"cdr:recordPath {rp} is not in the signed record"})
            continue
        problems = []
        sha = fo.get("sha256").lower() if isinstance(fo.get("sha256"), str) else None
        if sha != f["sha256"]:
            problems.append(f"sha256 {sha or '(none)'} vs signed {f['sha256']}")
        m = re.match(r"^(\d+)\s*(B)?$", fo["contentSize"].strip(), re.I) if isinstance(fo.get("contentSize"), str) else None
        if m and int(m.group(1)) != f["size_bytes"]:
            problems.append(f"contentSize {m.group(1)} vs signed {f['size_bytes']}")
        checks.append({"name": f"croissant {ident}", "result": "fail" if problems else "pass", **({"detail": "; ".join(problems)} if problems else {})})
        if not problems:
            result["croissant"]["bound_files"].append(ident)
    result["checks"] += checks
    if any(c["result"] == "fail" for c in checks) and result["verdict"] in ("VALID", "DATASET_MISMATCH"):
        result.update(verdict="INVALID", reason="the Croissant metadata disagrees with the signed record")
    return result


# ── certifieddata.manifest.v1 (GET /api/certificates/:id/signed-payload) ──
def verify_manifest(envelope: Dict[str, Any], public_key: str, expected_key_id: Optional[str] = None) -> Dict[str, Any]:
    if not isinstance(envelope, dict) or not isinstance(envelope.get("payload"), dict) or not isinstance(envelope.get("signature"), dict):
        return {"verified": False, "reason": "envelope must have payload and signature objects"}
    sig = envelope["signature"]
    alg = sig.get("alg") or sig.get("algorithm")
    if str(alg).lower() != "ed25519":
        return {"verified": False, "alg": alg, "reason": f"unsupported algorithm {alg}"}
    if expected_key_id and sig.get("key_id") != expected_key_id:
        return {"verified": False, "alg": alg, "key_id": sig.get("key_id"), "reason": "key_id does not match the expected key"}
    value = sig.get("value") or sig.get("signature")
    if not _is_str(value):
        return {"verified": False, "alg": alg, "reason": "signature value missing"}
    ok = verify_ed25519(canonical_bytes(envelope["payload"]), value, public_key)
    if ok:
        return {"verified": True, "alg": "Ed25519", "key_id": sig.get("key_id")}
    return {"verified": False, "alg": "Ed25519", "key_id": sig.get("key_id"), "reason": "signature does not verify"}


def revoked_detail(key):
    """Wording for a key that is no longer trusted. Retired keys fail like revoked ones in this verifier."""
    if key.get("revoked_via") == "retired":
        return "key retired (listed in retired[]); this verifier fails records signed by retired keys, like revoked ones"
    return f"key revoked ({key.get('revoked_at')})"
