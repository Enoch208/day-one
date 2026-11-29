import json
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app.docs_ingestion import review
from app.orchestrator.fixture import revision

LIVE_CAMPAIGN = json.loads((Path(__file__).resolve().parents[1] / "targets/partner_evidence.json").read_text())

QUALIFICATIONS = {
    "apify": "Qualify the Rookie and independently check the expected item in the approved sandbox dataset.",
    "box": "Qualify the Rookie and independently check the expected metadata of the approved sandbox folder.",
    "fly": "Qualify the Rookie and check the expected result on the approved disposable Sprite.",
    "ollama": "Qualify the Rookie and validate the approved model response against the frozen schema.",
    "pinecone": "Qualify the Rookie and verify the known match in the approved sandbox namespace.",
    "typesafe": "Qualify the Rookie and independently validate the typed judgment against the synthetic input.",
}


def requests_for_goal(db, owner, target, goal):
    receipt = db.execute(
        """SELECT r.request_key,r.revision,e.occurred_at,json_extract(e.payload,'$.reason') AS reason,
                  count(*) OVER () AS total
           FROM owner_requests o JOIN requests r ON o.request_id=r.request_key
           JOIN url_approvals a ON a.owner=o.owner AND a.digest=r.revision
           JOIN url_reviews v ON v.sequence=a.review_id AND v.owner=o.owner AND v.target=r.guide
           JOIN events e ON e.seq=(SELECT max(x.seq) FROM events x WHERE x.request_key=r.request_key
                                    AND x.kind='blocked' AND json_extract(x.payload,'$.revision')=r.revision)
           WHERE o.owner=? AND r.guide=? AND json_extract(r.plan,'$.goal')=? AND r.state='BLOCKED'
           ORDER BY e.seq DESC LIMIT 1""", (owner, target, goal),
    ).fetchone()
    if receipt is None:
        return {"blocked": 0, "latest_blocked": None}
    return {"blocked": receipt["total"], "latest_blocked": {
        "request_id": receipt["request_key"], "approval_revision": receipt["revision"],
        "recorded_at": receipt["occurred_at"], "reason": receipt["reason"],
    }}


def row_for_seed(db, owner, seed, now):
    target = review.target_key(seed["url"])
    head = review.head(db, owner, target)
    requests = requests_for_goal(db, owner, target, seed["goal"])
    live = LIVE_CAMPAIGN["targets"].get(seed["id"])
    if live and live["goal_sha256"] != revision({"url": seed["url"], "goal": seed["goal"]}):
        live = None
    row = {**seed, "source": None, "approval": None, "requests": requests, "live_qualification": live,
           "goal_execution": {"state": "NOT_RUN", "receipt": None}, "qualification": QUALIFICATIONS[seed["id"]]}
    if head is None:
        return {**row, "next_action": "PREFLIGHT_SOURCE"}
    plan = json.loads(head["plan"])
    row["source"] = {
        "review_id": head["sequence"], "revision": head["digest"], "fetched_at": head["fetched_at"],
        "sha256": plan["source_sha256"], "bytes": plan["source_bytes"],
        "matches_official_goal": plan["goal"] == seed["goal"],
    }
    if not row["source"]["matches_official_goal"]:
        return {**row, "next_action": "PREFLIGHT_OFFICIAL_GOAL"}
    approval = db.execute(
        """SELECT a.digest,a.policy,a.approved_at FROM url_current_approvals c
           JOIN url_approvals a ON a.digest=c.digest AND c.review_id=a.review_id
           WHERE a.owner=? AND a.review_id=?""", (owner, head["sequence"]),
    ).fetchone()
    if approval is None:
        return {**row, "next_action": "REVIEW_APPROVAL"}
    scope = json.loads(approval["policy"])["credential_scope"]
    expired = bool(scope and datetime.fromisoformat(scope["expires_at"]) <= now)
    row["approval"] = {"revision": approval["digest"], "approved_at": approval["approved_at"],
                       "credential_scope": "expired" if expired else ("approved" if scope else "none")}
    if expired:
        return {**row, "next_action": "RENEW_SCOPE"}
    latest = requests["latest_blocked"]
    if latest is None or latest["approval_revision"] != approval["digest"]:
        return {**row, "next_action": "RECORD_REQUEST"}
    return {**row, "next_action": "QUALIFY_RUNNER_AND_GOAL"}


def board(store, owner):
    now = datetime.now(UTC)
    with closing(store.connect()) as db:
        db.execute("BEGIN")
        targets = [row_for_seed(db, owner, seed, now) for seed in review.SEEDS.values()]
    return {"summary": {"targets": len(targets), "sources_fetched": sum(r["source"] is not None for r in targets),
                        "current_approvals": sum(r["approval"] is not None and r["approval"]["credential_scope"] != "expired"
                                                 for r in targets),
                        "blocked_requests": sum(r["requests"]["blocked"] for r in targets),
                        "executed_goals": sum(r["goal_execution"]["receipt"] is not None for r in targets)},
            "live_qualification": {"measured_on": LIVE_CAMPAIGN["measured_on"],
                                   "passed": sum((r["live_qualification"] or {}).get("state") == "PASS" for r in targets)},
            "targets": targets}
