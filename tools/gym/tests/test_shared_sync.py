"""Sync guard for domain-neutral modules shared with SMC17/yard (canonical in SMC17/yard; vendored here byte-for-byte).

If this fails after an intentional edit: copy the file byte-for-byte to SMC17/yard
tools/gym/yard_sea_v0/<name> (canonical) and update SHARED_SHA256 in both repos' tests/test_shared_sync.py.
"""

import hashlib
import os
from pathlib import Path

import pytest

SHARED_SHA256 = {
    "failures.py": "b97f8daafa37c7b0083acf3cfc8d83f2734c5091c27aa203b5c00422ea717adb",
    "grading.py": "d677dd62bc84c729dc98b7dfab7f83e8102a829afea8b48ea72ea8ec7cb98301",
    "signed_log.py": "e7c7db90975dafa31f3ace44f828074ca39b7cfd7c2742163f2b23a00f50ea0d",
    "surrogate_eval.py": "52de6501de7f5ae5f39c9164067ea7cfcce260ac83edd2cb63f14397a70dc2ec",
    "tiered.py": "7d384863906ca592ed0b91c716fcaeec83e621e1b3b7de62ea4cd342efcc18e9",
}
PKG = Path(__file__).resolve().parents[1] / "strip_uas_v0"
SIBLING_PKG = Path("tools/gym/yard_sea_v0")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.mark.parametrize("name", sorted(SHARED_SHA256))
def test_shared_module_matches_pinned_checksum(name):
    assert _sha(PKG / name) == SHARED_SHA256[name]


def _sibling() -> Path | None:
    env = os.environ.get("SHARED_SIBLING_REPO")
    cands = [Path(env)] if env else []
    root = Path(__file__).resolve().parents[3]
    cands += [root.parent / n for n in ("yard", "wide-yard", "SMC17-yard", "yard-wt")]
    for c in cands:
        if (c / SIBLING_PKG).is_dir():
            return c / SIBLING_PKG
    return None


@pytest.mark.parametrize("name", sorted(SHARED_SHA256))
def test_shared_module_identical_to_sibling_checkout_if_present(name):
    sib = _sibling()
    if sib is None or not (sib / name).is_file():
        pytest.skip("SMC17/yard checkout with this module not found next to this repo")
    assert _sha(sib / name) == _sha(PKG / name)
