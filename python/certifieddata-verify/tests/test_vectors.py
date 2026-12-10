import copy
import json
import os
import subprocess
import sys

from certifieddata_verify import (
    canonical_bytes, compute_manifest_sha256, extract_cdr_from_croissant, load_keys,
    validate_cdr_payload, verify_cdr, verify_croissant, verify_manifest,
)

V = os.path.join(os.path.dirname(__file__), "vectors")


def read(name):
    with open(os.path.join(V, name), encoding="utf-8") as fh:
        return json.load(fh)


KEYS = load_keys(os.path.join(V, "keys.json"))


def test_canonical_bytes_match_vector():
    env = read("valid.cdr.json")
    with open(os.path.join(V, "canonical-payload.txt"), "rb") as fh:
        assert canonical_bytes(env["payload"]) == fh.read()
    assert compute_manifest_sha256(env["payload"]["files"]) == env["payload"]["manifest_sha256"]


def test_valid_with_files():
    r = verify_cdr(read("valid.cdr.json"), KEYS, dir=os.path.join(V, "data"))
    assert r["verdict"] == "VALID", r
    assert r["assurance_level"] == "generated"


def test_tampered_record_invalid():
    assert verify_cdr(read("tampered-record.cdr.json"), KEYS)["verdict"] == "INVALID"


def test_tampered_data_mismatch():
    r = verify_cdr(read("valid.cdr.json"), KEYS, dir=os.path.join(V, "tampered-data"))
    assert r["verdict"] == "DATASET_MISMATCH"


def test_unsorted_malformed():
    assert verify_cdr(read("unsorted-files.cdr.json"), KEYS)["verdict"] == "MALFORMED"


def test_unknown_key():
    env = read("valid.cdr.json")
    env["signatures"][0]["key_id"] = "someone-else"
    assert verify_cdr(env, KEYS)["verdict"] == "UNKNOWN_KEY"


def test_revoked_key():
    k = copy.deepcopy(KEYS)
    k["keys"][0]["revoked_at"] = "2026-12-01T00:00:00Z"
    assert verify_cdr(read("valid.cdr.json"), k)["verdict"] == "INVALID"


def test_no_emails_in_payload():
    p = read("valid.cdr.json")["payload"]
    p["dataset"]["description"] = "write to someone" + "@" + "example.org"
    assert any("email" in e for e in validate_cdr_payload(p))


def test_croissant_valid_and_bound():
    r = verify_croissant(read("data/croissant.json"), KEYS, dir=os.path.join(V, "data"))
    assert r["verdict"] == "VALID", r
    assert sorted(r["croissant"]["bound_files"]) == ["datasheet.txt", "transactions.csv"]


def test_croissant_hash_mismatch():
    assert verify_croissant(read("croissant-hash-mismatch.json"), KEYS)["verdict"] == "INVALID"


def test_croissant_expanded_value_form():
    doc = read("data/croissant.json")
    env = doc["cdr:record"]["cdr:envelope"]
    doc["cdr:record"]["cdr:envelope"] = {"@type": "@json", "@value": env}
    assert extract_cdr_from_croissant(doc) == env


def test_live_production_manifest():
    keys = load_keys(os.path.join(V, "prod-keys.json"))
    pem = keys["keys"][0]["public_key"]
    env = read("valid-manifest-v1.json")
    assert verify_manifest(env, pem, "ed25519-prod-2025-02")["verified"] is True
    env["payload"]["subject"]["dataset_name"] = "x"
    assert verify_manifest(env, pem)["verified"] is False


def test_cli_exit_codes():
    run = lambda *a: subprocess.run([sys.executable, "-m", "certifieddata_verify.cli", *a], capture_output=True, text=True)
    k = os.path.join(V, "keys.json")
    assert run(os.path.join(V, "data", "croissant.json"), "--keys", k).returncode == 0
    assert run(os.path.join(V, "valid.cdr.json"), "--keys", k, "--dir", os.path.join(V, "tampered-data")).returncode == 1  # DATASET_MISMATCH, same as npm
    assert run(os.path.join(V, "valid.cdr.json"), os.path.join(V, "tampered-record.cdr.json"), "--keys", k, "--record-only").returncode == 1


def _copy(tmp_path):
    import shutil
    shutil.copytree(os.path.join(V, "data"), tmp_path / "data")
    os.remove(tmp_path / "data" / "croissant.json")
    return tmp_path


def test_unlisted_file_is_named_and_strict_fails(tmp_path):
    from certifieddata_verify.core import load_keys, verify_cdr
    d = _copy(tmp_path)
    (d / "data" / "extra.csv").write_text("a\n")
    rec = json.load(open(os.path.join(V, "valid.cdr.json")))
    keys = load_keys(os.path.join(V, "keys.json"))
    r = verify_cdr(rec, keys, dir=str(d / "data"))
    assert r["verdict"] == "VALID" and r["unlisted_files"] == ["extra.csv"]
    assert r["reason"] == "signature, manifest and every listed file match"
    assert verify_cdr(rec, keys, dir=str(d / "data"), strict=True)["verdict"] == "DATASET_MISMATCH"


def test_cli_names_keys_and_trust_and_unlisted(tmp_path):
    d = _copy(tmp_path)
    (d / "data" / "extra.csv").write_text("a\n")
    k = os.path.join(V, "keys.json")
    run = lambda *a: subprocess.run([sys.executable, "-m", "certifieddata_verify.cli", *a], capture_output=True, text=True)
    r = run(os.path.join(V, "valid.cdr.json"), "--keys", k, "--dir", str(d / "data"))
    assert r.returncode == 0
    assert f"keys from   {os.path.abspath(k)}" in r.stdout
    assert "Trust comes from where you got that keys file" in r.stdout
    assert "extra.csv" in r.stdout and "--strict" in r.stdout
    assert run(os.path.join(V, "valid.cdr.json"), "--keys", k, "--dir", str(d / "data"), "--strict").returncode == 1


def test_missing_keys_file_is_friendly_and_help_lists_codes():
    run = lambda *a: subprocess.run([sys.executable, "-m", "certifieddata_verify.cli", *a], capture_output=True, text=True)
    r = run(os.path.join(V, "valid.cdr.json"), "--keys", "/nonexistent/keys.json")
    assert r.returncode == 2 and "keys file not found" in r.stderr and "Traceback" not in r.stderr
    h = run("--help").stdout
    for w in ("DATASET_MISMATCH", "UNKNOWN_KEY", "MALFORMED", "fingerprinted", "attested", "generated", "reviewed"):
        assert w in h


def test_retired_key_fails_like_npm(tmp_path):
    from certifieddata_verify.core import load_keys, verify_cdr
    kd = json.load(open(os.path.join(V, "keys.json")))
    kd["retired"] = [kd["keys"][0]["key_id"]]
    (tmp_path / "k.json").write_text(json.dumps(kd))
    rec = json.load(open(os.path.join(V, "valid.cdr.json")))
    assert verify_cdr(rec, load_keys(str(tmp_path / "k.json")))["verdict"] == "INVALID"


def _keys_with(tmp_path, field):
    k = read("keys.json")
    k[field] = [k["keys"][0]["key_id"]]
    p = tmp_path / f"keys-{field}.json"
    p.write_text(json.dumps(k))
    return str(p)


def test_retired_key_says_retired_and_exits_1(tmp_path):
    p = _keys_with(tmp_path, "retired")
    r = verify_cdr(read("valid.cdr.json"), load_keys(p))
    assert r["verdict"] == "INVALID"
    detail = " ".join(c.get("detail") or "" for c in r["checks"])
    assert "key retired (listed in retired[]); this verifier fails records signed by retired keys, like revoked ones" in detail
    assert "key revoked" not in detail
    run = lambda *a: subprocess.run([sys.executable, "-m", "certifieddata_verify.cli", *a], capture_output=True, text=True)
    for field in ("retired", "revoked"):
        assert run(os.path.join(V, "valid.cdr.json"), "--keys", _keys_with(tmp_path, field), "--record-only").returncode == 1
    assert "revoked or retired is INVALID (1)" in run("--help").stdout
