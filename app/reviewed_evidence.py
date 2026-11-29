import hashlib
import json
import os
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "targets/release_evidence.json"
PYYAML_OFFLINE_SHA256 = "ff9d738b81dca0544689d1c184cf24404955acfef9c8e729800f68ed03c9a587"
PYYAML_STARTER_SHA256 = "4ddee15da4ca0f016fe384a064387022d9c75f20744673ff90dc7abcd09b73f5"


def reviewed():
    expected = os.getenv("DAY_ONE_PROOF_SHA256")
    if not expected:
        return None
    try:
        raw = FILE.read_bytes()
    except OSError:
        return None
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected:
        return None
    data = json.loads(raw)
    return {**data, "artifact_sha256": digest}


def matched_pyyaml_hero(plan):
    """Associate prior evidence only with the exact official document and stock profile."""
    if plan.get("profile") != "stock-sprite-v1" or plan.get("media_type") != "text/html":
        return None
    hero = (reviewed() or {}).get("hero", {})
    source = hero.get("source", {})
    if (
        hero.get("starter_sha256") == PYYAML_STARTER_SHA256
        and source.get("url") == plan["source_url"] == plan["final_url"]
        and source.get("sha256") == plan["source_sha256"]
    ):
        return hero
    return None


def matches_pyyaml_example(plan):
    return matched_pyyaml_hero(plan) is not None
