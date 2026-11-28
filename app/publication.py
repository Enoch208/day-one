import hashlib
import json
import secrets
from contextlib import closing
from datetime import date

from fastapi import HTTPException

from app.orchestrator.fixture import GUIDES, MISSING_SDK, PROFILE, check_result, encode, revision
from app.verifier import packet

SCHEMA = """
CREATE TABLE IF NOT EXISTS publication_previews (
    id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES owner_requests(request_id),
    owner TEXT NOT NULL REFERENCES owners(id),
    digest TEXT NOT NULL,
    evidence_digest TEXT NOT NULL,
    projection TEXT NOT NULL,
    invalidated INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS current_publication_preview ON publication_previews(request_id) WHERE invalidated=0;
CREATE TABLE IF NOT EXISTS publications (
    slug TEXT PRIMARY KEY,
    preview_id TEXT NOT NULL UNIQUE REFERENCES publication_previews(id),
    approved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revoked_at TEXT
);
"""

VERDICTS = {"NOT_NEEDED", "NOT_REPRODUCED", "VERIFIED_REPAIR", "CONDITIONAL_REPAIR", "INCONCLUSIVE", "UNRESOLVED"}
SOURCES = {"owned-calculator-rule-v1": "Owned calculator rule", "fly-ollama": "Ollama connector proposal"}
STEPS = {"install-sdk": "Install the bundled SDK", "calculate": "Run the calculation"}


def evidence_error():
    return HTTPException(409, "A measured owned calculator run with consistent evidence is required")


def summarize_steps(plan, rows):
    if [row["step"] for row in rows] != plan["steps"]:
        raise evidence_error()
    result = rows[-1]
    if result["stdout"] == "42\n":
        observation = "The calculation returned 42."
    elif result["stdout"] == "21\n":
        observation = "The calculation returned 21."
    elif result.get("diagnostic") == MISSING_SDK:
        observation = "The example could not import the bundled SDK."
    else:
        observation = "The calculation did not produce the expected answer."
    return {
        "status": "PASS" if check_result(plan, rows) else "FAIL",
        "steps": [{"action": STEPS[row["step"]], "exit": "zero" if row["exit_code"] == 0 else "nonzero"}
                  for row in rows], "observation": observation,
    }


def summarize_experiment(key, plan, proof):
    if proof["original_revision"] != revision(plan) or proof["verdict"] not in VERDICTS:
        raise evidence_error()
    if proof.get("repair_mode", "fixture") not in {"fixture", "fly-ollama"}:
        raise evidence_error()
    if set(proof["arms"]) - {"A", "A-prime", "X", "B"}:
        raise evidence_error()
    source = None
    patched = None
    if proof["proposal"]:
        proposal = proof["proposal"]
        source = SOURCES[proposal["source"]]
        if (proposal["source"] == "fly-ollama") != (proof["repair_mode"] == "fly-ollama"):
            raise evidence_error()
        patched = {**plan, "steps": ["install-sdk", "calculate"]}
        if proposal["steps"] != patched["steps"] or proposal["revision"] != revision(patched):
            raise evidence_error()
    arms = []
    for name in ("A", "A-prime", "X", "B"):
        if name not in proof["arms"]:
            continue
        arm = proof["arms"][name]
        arm_plan = patched if name in {"X", "B"} else plan
        if arm_plan is None or revision(arm_plan) != arm["revision"]:
            raise evidence_error()
        if arm["status"] == "ERROR":
            measured = {"status": "ERROR", "steps": [], "observation": "The runner could not complete this arm."}
        else:
            measured = summarize_steps(arm_plan, arm["steps"])
        if measured["status"] != arm["status"]:
            raise evidence_error()
        arms.append({"name": name, **measured})
    if proof["verdict"] == "VERIFIED_REPAIR":
        if not patched or [a["status"] for a in arms] != ["FAIL", "FAIL", "PASS", "PASS"]:
            raise evidence_error()
        if not proof.get("packet_sha256") or revision(packet.content(key, plan, proof)) != proof["packet_sha256"]:
            raise HTTPException(409, "A verified repair needs an intact private repair packet")
    return {"verdict": proof["verdict"], "proposal_source": source, "arms": arms}


def evidence(db, key, owner):
    row = db.execute(
        """SELECT r.*,a.plan AS approved_plan FROM owner_requests o JOIN requests r ON o.request_id=r.request_key
           LEFT JOIN approvals a ON a.owner=o.owner AND a.revision=r.revision WHERE o.request_id=? AND o.owner=?""",
        (key, owner),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Request unavailable")
    if row["guide"] not in GUIDES or row["state"] not in {"PASSED", "FAILED"} or row["approved_plan"] != row["plan"]:
        raise evidence_error()
    events = db.execute(
        """SELECT kind,payload,occurred_at FROM events WHERE request_key=? AND attempt=? ORDER BY seq""",
        (key, row["attempt"]),
    ).fetchall()
    experiment = db.execute("SELECT receipt FROM fixture_experiments WHERE request_id=?", (key,)).fetchone()
    try:
        plan = json.loads(row["plan"])
        if (plan["guide"] != row["guide"] or plan["profile"] != PROFILE or revision(plan) != row["revision"]
                or plan["oracle"] != {"version": "exact-output-v1", "exit_code": 0, "stdout": "42\n"}):
            raise evidence_error()
        rows = [json.loads(e["payload"]) for e in events if e["kind"] == "step"]
        baseline = summarize_steps(plan, rows)
        final = events[-1]
        receipt = json.loads(final["payload"])
        if (final["kind"] != "finished" or receipt["oracle"] != plan["oracle"]
                or receipt["matched"] is not (baseline["status"] == "PASS")
                or receipt["matched"] is not (row["state"] == "PASSED")):
            raise evidence_error()
        projection = {
            "schema": "owned-calculator-replay-v1", "target": "Owned calculator fixture",
            "guide": "Complete guide" if row["guide"] == "complete" else "Guide with a missing install step",
            "goal": "Double 21 and return 42.", "profile": PROFILE,
            "measured_date": date.fromisoformat(final["occurred_at"][:10]).isoformat(), "baseline": baseline,
            "experiment": summarize_experiment(key, plan, json.loads(experiment["receipt"])) if experiment else None,
        }
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise evidence_error() from error
    fingerprint = revision({"revision": row["revision"], "events": [dict(e) for e in events],
                            "experiment": experiment["receipt"] if experiment else None})
    return projection, fingerprint


def link(row):
    return {"slug": row["slug"], "path": "/r/" + row["slug"], "digest": row["digest"]}


def preview(store, key, owner):
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        projection, evidence_digest = evidence(db, key, owner)
        digest = revision(projection)
        saved = db.execute(
            "SELECT * FROM publication_previews WHERE request_id=? AND owner=? AND invalidated=0", (key, owner),
        ).fetchone()
        if saved and (saved["evidence_digest"], saved["digest"]) == (evidence_digest, digest):
            preview_id = saved["id"]
        else:
            if saved:
                db.execute("UPDATE publication_previews SET invalidated=1 WHERE id=?", (saved["id"],))
            preview_id = secrets.token_urlsafe(24)
            db.execute(
                "INSERT INTO publication_previews(id,request_id,owner,digest,evidence_digest,projection) VALUES (?,?,?,?,?,?)",
                (preview_id, key, owner, digest, evidence_digest, encode(projection)),
            )
        active = db.execute(
            """SELECT p.slug,v.digest FROM publications p JOIN publication_previews v ON p.preview_id=v.id
               WHERE v.request_id=? AND v.owner=? AND p.revoked_at IS NULL""", (key, owner),
        ).fetchone()
        return {"preview_id": preview_id, "digest": digest, "projection": projection,
                "publication": link(active) if active else None}


def approve(store, owner, preview_id, digest):
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        saved = db.execute("SELECT * FROM publication_previews WHERE id=? AND owner=?", (preview_id, owner)).fetchone()
        if saved is None:
            raise HTTPException(404, "Preview unavailable")
        if saved["invalidated"] or saved["digest"] != digest:
            raise HTTPException(409, "Review the current preview before publishing")
        projection, evidence_digest = evidence(db, saved["request_id"], owner)
        if (saved["evidence_digest"] != evidence_digest or saved["projection"] != encode(projection)
                or revision(projection) != digest):
            raise HTTPException(409, "The evidence changed. Review the current preview.")
        prior = db.execute("SELECT slug,revoked_at FROM publications WHERE preview_id=?", (preview_id,)).fetchone()
        if prior and prior["revoked_at"]:
            raise HTTPException(409, "Review a new preview after revocation")
        if prior:
            return link({"slug": prior["slug"], "digest": digest})
        db.execute(
            """UPDATE publications SET revoked_at=CURRENT_TIMESTAMP WHERE revoked_at IS NULL AND preview_id IN
               (SELECT id FROM publication_previews WHERE request_id=? AND owner=?)""", (saved["request_id"], owner),
        )
        slug = secrets.token_urlsafe(24)
        db.execute("INSERT INTO publications(slug,preview_id) VALUES (?,?)", (slug, preview_id))
        return link({"slug": slug, "digest": digest})


def revoke(store, owner, slug):
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        saved = db.execute(
            """SELECT v.request_id,p.revoked_at FROM publications p JOIN publication_previews v ON p.preview_id=v.id
               WHERE p.slug=? AND v.owner=?""", (slug, owner),
        ).fetchone()
        if saved is None:
            raise HTTPException(404, "Publication unavailable")
        if saved["revoked_at"] is None:
            db.execute("UPDATE publications SET revoked_at=CURRENT_TIMESTAMP WHERE slug=?", (slug,))
            db.execute("UPDATE publication_previews SET invalidated=1 WHERE request_id=? AND owner=?",
                       (saved["request_id"], owner))


def replay(store, slug):
    with closing(store.connect()) as db:
        saved = db.execute(
            """SELECT v.projection,v.digest FROM publications p JOIN publication_previews v ON p.preview_id=v.id
               WHERE p.slug=? AND p.revoked_at IS NULL""", (slug,),
        ).fetchone()
        if saved and hashlib.sha256(saved["projection"].encode()).hexdigest() == saved["digest"]:
            return json.loads(saved["projection"])
    raise HTTPException(404, "Replay unavailable", headers={"Cache-Control": "no-store"})
