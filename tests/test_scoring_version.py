"""Fails when scoring code changes, so nobody shifts a client's scores without noticing."""

import hashlib

from growth_harness.paths import repo_root
from growth_harness.scoring.baseline import SCORER_ID

RULES = ("scoring/baseline.py", "scoring/untrusted.py", "textutil.py", "validators/failure_classify.py")
REVIEWED = ("baseline-v2", "f3a93c8c033afecae151a9e88c089c80b95a8be4cfeb9cc85493057a01c44ff5")


def test_scoring_change_was_reviewed():
    digest = hashlib.sha256()
    for name in RULES:
        digest.update((repo_root() / "src" / "growth_harness" / name).read_bytes())
    assert (SCORER_ID, digest.hexdigest()) == REVIEWED, (
        "Scoring code changed. If any answer could now score differently, raise SCORER_ID, which asks every "
        "locked client for a new baseline. Then update REVIEWED to the new pair."
    )
