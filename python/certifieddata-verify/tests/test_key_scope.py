import base64
import copy
import json
import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from certifieddata_verify import (
    canonical_bytes, is_cdm_evidence_key_id, key_may_sign, load_keys, products_for_key, verify_cdr,
)

V = os.path.join(os.path.dirname(__file__), "vectors")
DATA = os.path.join(V, "data")
CORE = ["certificates", "decisions", "datasets"]
CDM = ["portable_evidence", "cdm_receipts", "cdm_dataset_records"]


def _record(key_id):
    """The vector payload, re-signed at test time with a fresh key (no private key is committed)."""
    with open(os.path.join(V, "valid.cdr.json"), encoding="utf-8") as fh:
        env = json.load(fh)
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    sig = base64.b64encode(priv.sign(canonical_bytes(env["payload"]))).decode()
    env["signatures"] = [{"alg": "Ed25519", "key_id": key_id, "value": sig}]
    return env, pub


def _verify(key_id, **entry):
    env, pub = _record(key_id)
    doc = {"issuer": "t", "keys": [{"key_id": key_id, "algorithm": "Ed25519", "public_key_pem": pub, **entry}]}
    return verify_cdr(env, _load(doc), dir=DATA)


def _load(doc, _n=[0]):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "keys.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        return load_keys(p)


def _signer_detail(r):
    return [c.get("detail", "") for c in r["checks"] if c["name"].startswith("signature")]


def test_helpers_match_npm_rule():
    assert is_cdm_evidence_key_id("CDM-Evidence-2026") and not is_cdm_evidence_key_id("other-cdm-evidence-1")
    assert products_for_key({"key_id": "plain"}) == CORE
    assert products_for_key({"key_id": "plain", "products": ["datasets"]}) == ["datasets"]
    assert products_for_key({"key_id": "cdm-evidence-1"}) == CDM
    assert key_may_sign({"key_id": "cdm-evidence-1"}, "cdm_dataset_records")
    assert not key_may_sign({"key_id": "cdm-evidence-1"}, "certificates")


def test_key_without_products_accepted_for_dataset_record():
    assert _verify("plain-key-1")["verdict"] == "VALID"


def test_products_list_without_needed_product_refused():
    r = _verify("plain-key-2", products=["certificates"])
    assert r["verdict"] == "INVALID"
    assert any("not scoped for dataset records" in d for d in _signer_detail(r))


def test_products_list_with_datasets_accepted():
    assert _verify("plain-key-3", products=["datasets"])["verdict"] == "VALID"


def test_cdm_key_scoped_to_cdm_products_only():
    # npm rule: cdm_dataset_records is a CDM product, so a CDR signature is accepted ...
    assert _verify("cdm-evidence-2026")["verdict"] == "VALID"
    # ... but a widened products list cannot add core products.
    widened = {"key_id": "cdm-evidence-2026", "products": CORE + CDM}
    assert products_for_key(widened) == CDM
    assert not key_may_sign(widened, "certificates") and not key_may_sign(widened, "datasets")
    assert _verify("CDM-EVIDENCE-2026", products=CORE + CDM)["verdict"] == "VALID"


def test_revocation_reported_before_scope():
    r = _verify("plain-key-4", products=["certificates"], revoked_at="2026-12-01T00:00:00Z")
    details = _signer_detail(r)
    assert r["verdict"] == "INVALID" and any("revoked" in d for d in details) and not any("not scoped" in d for d in details)


def test_load_keys_carries_products():
    keys = _load({"keys": [{"key_id": "a", "public_key": "x", "products": ["datasets", 3]}, {"key_id": "b", "public_key": "x"}]})
    assert keys["keys"][0]["products"] == ["datasets"] and "products" not in keys["keys"][1]
