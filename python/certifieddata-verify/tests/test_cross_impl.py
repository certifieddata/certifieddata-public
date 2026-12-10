"""Cross-implementation check: the Python CLI must print the same text and exit with the same code as the
npm verifier (@certifieddata/verify) on every test vector. cross/expected.json was produced by the npm CLI
(regenerate it when the npm output changes)."""
import json
import os
import subprocess
import sys

import pytest

V = os.path.join(os.path.dirname(__file__), "vectors")
CASES = json.load(open(os.path.join(V, "cross", "expected.json"), encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[" ".join(c["args"]) for c in CASES])
def test_same_output_and_exit_code_as_npm(case):
    r = subprocess.run([sys.executable, "-m", "certifieddata_verify.cli", *case["args"]], cwd=V,
                       capture_output=True, text=True, encoding="utf-8", env={**os.environ, "NO_COLOR": "1", "PYTHONIOENCODING": "utf-8"})
    real = os.path.realpath(V)
    norm = lambda s: s.replace(real, "<VECTORS>").replace(V, "<VECTORS>").replace("\\", "/")
    assert r.returncode == case["exit"]
    assert norm(r.stdout) == case["stdout"]
    assert norm(r.stderr) == case["stderr"]
