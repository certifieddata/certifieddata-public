"""Verify CertifiedData records offline.

Python twin of the reference verifier ``@certifieddata/verify`` (npm).
Spec: https://certifieddata.io/spec/cdr/v1
"""
from .core import (
    ASSURANCE_LEVELS,
    CDR_ENVELOPE_VERSION,
    CDR_NS,
    CDR_PAYLOAD_VERSION,
    canonical_bytes,
    compute_manifest_sha256,
    extract_cdr_from_croissant,
    is_cdm_evidence_key_id,
    is_cdr,
    is_croissant_with_cdr,
    key_may_sign,
    load_keys,
    products_for_key,
    validate_cdr_payload,
    verify_cdr,
    verify_croissant,
    verify_ed25519,
    verify_manifest,
)

__version__ = "0.3.4"
__all__ = [
    "ASSURANCE_LEVELS", "CDR_ENVELOPE_VERSION", "CDR_NS", "CDR_PAYLOAD_VERSION",
    "canonical_bytes", "compute_manifest_sha256", "extract_cdr_from_croissant", "is_cdm_evidence_key_id", "is_cdr", "key_may_sign", "products_for_key",
    "is_croissant_with_cdr", "load_keys", "validate_cdr_payload", "verify_cdr", "verify_croissant",
    "verify_ed25519", "verify_manifest", "__version__",
]
