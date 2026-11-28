import hashlib
import json
import re
from contextlib import closing
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from markdown_it import MarkdownIt
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.docs_ingestion.fetch import ReviewError, Snapshot, canonical_url, public_host
from app.orchestrator.fixture import encode, revision

SEEDS = {row["id"]: row for row in json.loads(
    (Path(__file__).resolve().parents[2] / "targets/quickstarts.json").read_text()
)}
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Host = Annotated[str, StringConstraints(min_length=1, max_length=253)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)]
Effect = Literal["local_workspace", "download_dependencies", "read_sandbox"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS url_reviews (
    sequence INTEGER PRIMARY KEY, owner TEXT NOT NULL REFERENCES owners(id),
    target TEXT NOT NULL, digest TEXT NOT NULL, plan TEXT NOT NULL,
    source BLOB NOT NULL, fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS url_review_head ON url_reviews(owner,target,sequence);
CREATE TABLE IF NOT EXISTS url_approvals (
    owner TEXT NOT NULL REFERENCES owners(id), digest TEXT NOT NULL,
    review_id INTEGER NOT NULL REFERENCES url_reviews(sequence),
    policy TEXT NOT NULL, approved_at TEXT NOT NULL, PRIMARY KEY(owner,digest)
);
CREATE TABLE IF NOT EXISTS url_current_approvals (
    review_id INTEGER PRIMARY KEY REFERENCES url_reviews(sequence), digest TEXT NOT NULL
);
"""


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CredentialScope(Input):
    host: Host
    resource: Text
    access: Literal["sandbox_read"]
    expires_at: datetime

    @model_validator(mode="after")
    def bounded(self):
        if self.expires_at.tzinfo is None:
            raise ValueError("A timezone is required")
        self.host = public_host(self.host)
        return self


class Candidate(Input):
    url: str | None = Field(default=None, min_length=1, max_length=2048)
    target_id: str | None = Field(default=None, min_length=1, max_length=80)
    goal: Text | None = None
    redirect_hosts: list[Host] = Field(default_factory=list, max_length=8)
    execution_hosts: list[Host] = Field(default_factory=list, max_length=16)
    effects: list[Effect] = Field(default_factory=lambda: ["local_workspace"], max_length=3)
    credential_scope: CredentialScope | None = None

    @model_validator(mode="after")
    def validate_target(self):
        if (self.url is None) == (self.target_id is None):
            raise ValueError("Supply a URL or a target ID")
        if self.url and self.goal is None:
            raise ValueError("Supply an observable goal")
        self.execution_hosts = sorted({public_host(h) for h in self.execution_hosts})
        self.redirect_hosts = sorted({public_host(h) for h in self.redirect_hosts})
        self.effects = sorted(set(self.effects))
        if self.credential_scope and (
            self.credential_scope.host not in self.execution_hosts or "read_sandbox" not in self.effects
            or self.credential_scope.expires_at <= datetime.now(UTC)
        ):
            raise ValueError("Sandbox scope requires a reviewed host, read effect and future expiry")
        return self


class Consent(Input):
    review_id: int = Field(gt=0)
    revision: Digest
    execution_hosts: list[Host] | None = Field(default=None, max_length=16)
    effects: list[Effect] | None = Field(default=None, max_length=3)
    allow_reviewed_credential: bool = Field(default=False, strict=True)


class CodeExamples(HTMLParser):
    def __init__(self):
        super().__init__()
        self.pre = None
        self.ignore = 0
        self.blocks = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "template"}:
            self.ignore += 1
        elif not self.ignore and tag == "pre":
            self.pre = []
        elif self.pre is not None and tag == "br":
            self.pre.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "template"}:
            self.ignore = max(0, self.ignore - 1)
        elif not self.ignore and tag == "pre" and self.pre is not None:
            self.blocks.append("".join(self.pre))
            self.pre = None

    def handle_data(self, data):
        if not self.ignore and self.pre is not None:
            self.pre.append(data)


def make_plan(candidate: Candidate, goal: str, snapshot: Snapshot):
    try:
        text = snapshot.data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ReviewError("Expected a UTF-8 document") from error
    if not text.strip() or "\x00" in text:
        raise ReviewError("Expected nonempty documentation text")
    if snapshot.media in {"text/html", "application/xhtml+xml"}:
        parser = CodeExamples()
        parser.feed(text)
        parser.close()
        blocks = parser.blocks
    else:
        parser = MarkdownIt("commonmark").disable("inline")
        blocks = [token.content for token in parser.parse(text) if token.type in {"fence", "code_block"}]
    if len(blocks) > 128 or any(len(block) > 65536 for block in blocks):
        raise ReviewError("Too many or oversized examples for one review")
    candidates = set()
    for block in blocks:
        for link in re.findall(r"https://[^\s<>\"'`]+", block, re.I):
            try:
                candidates.add(urlsplit(canonical_url(link)).hostname)
            except ReviewError:
                continue
    code = "\n".join(blocks)
    registries = set()
    if re.search(r"\b(?:pip3?|uv pip|uv)\s+(?:install|add)\b", code):
        registries.update(("pypi.org", "files.pythonhosted.org"))
    if re.search(r"\b(?:npm|pnpm|yarn)\s+(?:install|add|i)\b", code):
        registries.add("registry.npmjs.org")
    credential_names = sorted(set(re.findall(r"\b[A-Z][A-Z0-9_]{1,60}_(?:API_KEY|ACCESS_TOKEN|TOKEN|SECRET)\b", text)))
    return {
        "source_url": snapshot.urls[0], "final_url": snapshot.urls[-1], "redirect_chain": list(snapshot.urls),
        "source_sha256": hashlib.sha256(snapshot.data).hexdigest(), "media_type": snapshot.media,
        "source_bytes": len(snapshot.data), "goal": goal, "profile": "stock-sprite-v1",
        "examples": [{"anchor": f"block-{i}", "text": code} for i, code in enumerate(blocks, 1)],
        "redirect_hosts": candidate.redirect_hosts,
        "referenced_hosts": sorted(candidates), "fetch_hosts": sorted({urlsplit(u).hostname for u in snapshot.urls}),
        "candidate_package_hosts": sorted(registries), "credential_names_mentioned": credential_names,
        "policy": {"execution_hosts": candidate.execution_hosts, "effects": candidate.effects,
                   "credential_scope": candidate.credential_scope.model_dump(mode="json") if candidate.credential_scope else None},
        "assessment": {"execution": "BLOCKED", "reason": "External runner and goal oracle require qualification",
                       "commands": "Examples require review before compilation", "cost": "unknown",
                       "dependency_sizes": "unknown", "credential_requirements": "unverified"},
    }


class MissingReview(Exception):
    pass


class StaleReview(Exception):
    pass


def target_key(url):
    return "url-" + hashlib.sha256(url.encode()).hexdigest()


def head(conn, owner, target):
    return conn.execute("SELECT sequence,digest,plan,fetched_at FROM url_reviews WHERE owner=? AND target=? ORDER BY sequence DESC LIMIT 1",
                        (owner, target)).fetchone()


def resolve(store, owner, candidate):
    if candidate.url:
        return canonical_url(candidate.url), candidate.goal
    if candidate.target_id in SEEDS:
        seed = SEEDS[candidate.target_id]
        return seed["url"], candidate.goal or seed["goal"]
    with closing(store.connect()) as conn:
        row = head(conn, owner, candidate.target_id)
    if row is None:
        raise MissingReview()
    plan = json.loads(row["plan"])
    return plan["source_url"], candidate.goal or plan["goal"]


def current_sequence(store, owner, source):
    with closing(store.connect()) as conn:
        row = head(conn, owner, target_key(source))
        return row["sequence"] if row else None


def record(store, owner, plan, snapshot, expected_sequence):
    with closing(store.connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        return record_in(conn, owner, plan, snapshot, expected_sequence)


def record_in(conn, owner, plan, snapshot, expected_sequence):
    target = target_key(plan["source_url"])
    digest = revision(plan)
    row = head(conn, owner, target)
    if row is not None and row["sequence"] != expected_sequence and row["digest"] != digest:
        raise StaleReview()
    if row is None or row["digest"] != digest:
        row = conn.execute(
            """INSERT INTO url_reviews(owner,target,digest,plan,source,fetched_at)
               VALUES (?,?,?,?,?,?) RETURNING sequence,fetched_at""",
            (owner, target, digest, encode(plan), snapshot.data, datetime.now(UTC).isoformat()),
        ).fetchone()
    return {"review_id": row["sequence"], "revision": digest, "target_id": target,
            "fetched_at": row["fetched_at"], "plan": plan}


def approve(store, owner, consent):
    with closing(store.connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT target,sequence,digest,plan FROM url_reviews WHERE owner=? AND sequence=?", (owner, consent.review_id)).fetchone()
        if row is None:
            raise MissingReview()
        if row["digest"] != consent.revision or head(conn, owner, row["target"])["sequence"] != row["sequence"]:
            raise StaleReview()
        reviewed = json.loads(row["plan"])["policy"]
        hosts = reviewed["execution_hosts"] if consent.execution_hosts is None else sorted({public_host(h) for h in consent.execution_hosts})
        effects = reviewed["effects"] if consent.effects is None else sorted(set(consent.effects))
        if not set(hosts) <= set(reviewed["execution_hosts"]) or not set(effects) <= set(reviewed["effects"]):
            raise ReviewError("Approval may only narrow the reviewed scope")
        credential = reviewed["credential_scope"] if consent.allow_reviewed_credential else None
        if consent.allow_reviewed_credential and (
            not credential or credential["host"] not in hosts or "read_sandbox" not in effects
            or datetime.fromisoformat(credential["expires_at"]) <= datetime.now(UTC)
        ):
            raise ReviewError("Credential scope was not reviewed or has expired")
        policy = {"review_id": consent.review_id, "source_revision": consent.revision, "execution_hosts": hosts,
                  "effects": effects, "credential_scope": credential, "tier": "T1"}
        digest = revision(policy)
        inserted = conn.execute("""INSERT INTO url_approvals VALUES (?,?,?,?,?) ON CONFLICT(owner,digest) DO NOTHING""",
                     (owner, digest, consent.review_id, encode(policy), datetime.now(UTC).isoformat()))
        if inserted.rowcount:
            conn.execute("""INSERT INTO url_current_approvals VALUES (?,?)
                            ON CONFLICT(review_id) DO UPDATE SET digest=excluded.digest""", (consent.review_id, digest))
        active = conn.execute("SELECT digest FROM url_current_approvals WHERE review_id=?", (consent.review_id,)).fetchone()
        return {"revision": digest, "target_id": row["target"], "policy": policy,
                "current": active["digest"] == digest, "execution": "BLOCKED"}


def registry(store, owner):
    with closing(store.connect()) as conn:
        rows = conn.execute(
            """SELECT a.digest,a.approved_at,r.target,r.digest AS source_revision,a.digest=c.digest AND r.sequence =
               (SELECT MAX(sequence) FROM url_reviews v WHERE v.owner=r.owner AND v.target=r.target) AS current
               FROM url_approvals a JOIN url_reviews r ON a.review_id=r.sequence
               JOIN url_current_approvals c ON c.review_id=r.sequence WHERE a.owner=? ORDER BY a.approved_at DESC""", (owner,))
        return {"seeds": list(SEEDS.values()), "approvals": [dict(row) for row in rows]}


def approval_record(conn, owner, digest):
    return conn.execute(
        """SELECT r.target,r.sequence,r.plan,r.fetched_at,a.policy,a.approved_at,c.digest AS current_digest FROM url_approvals a JOIN url_reviews r ON r.sequence=a.review_id JOIN url_current_approvals c ON c.review_id=r.sequence
           WHERE a.owner=? AND a.digest=?""", (owner, digest)).fetchone()


def snapshot_review(store, owner, digest):
    with closing(store.connect()) as conn:
        row = approval_record(conn, owner, digest)
        if row is None:
            raise MissingReview()
        return {"revision": digest, "target_id": row["target"], "plan": json.loads(row["plan"]),
                "policy": json.loads(row["policy"]), "approved_at": row["approved_at"], "fetched_at": row["fetched_at"]}


def enqueue(conn, store, owner, key, digest, existing, priority):
    row = approval_record(conn, owner, digest)
    if row is None:
        raise MissingReview()
    if existing:
        saved = conn.execute("SELECT revision,priority FROM requests WHERE request_key=?", (key,)).fetchone()
        if saved["revision"] != digest or saved["priority"] != priority:
            raise StaleReview()
        return
    if row["current_digest"] != digest or head(conn, owner, row["target"])["sequence"] != row["sequence"]:
        raise StaleReview()
    policy = json.loads(row["policy"])
    scope = policy["credential_scope"]
    if scope and datetime.fromisoformat(scope["expires_at"]) <= datetime.now(UTC):
        raise StaleReview()
    plan = {**json.loads(row["plan"]), "policy": policy}
    conn.execute(
        """INSERT INTO requests(request_key,guide,revision,plan,state,priority) VALUES (?,?,?,?,'BLOCKED',?)""",
        (key, row["target"], digest, encode(plan), priority))
    store.event(conn, key, 0, "blocked", {"revision": digest, "reason": plan["assessment"]["reason"]})
