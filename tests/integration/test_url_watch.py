import asyncio
import json
import subprocess
import sys
import time
import uuid
from contextlib import asynccontextmanager, closing
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest

from app import url_watch, watch, watch_delivery, watch_wake
from app.api.owner import COOKIE
from app.auth import OwnerStore, digest as token_digest
from app.docs_ingestion import fetch, review
from app.main import app
from app.orchestrator import rookies

ORIGIN = "https://dayone.test"
SOURCE = "https://docs.example.com/guide"
REDIRECTS = ["assets.example.com"]
ORIGINAL = b"# Guide\n\n```text\nread example\n```\n"
CHANGED = b"# Guide\n\n```text\npip install demo\nread https://api.example.com/ SANDBOX_API_KEY\n```\n"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def enrolled(tmp_path, monkeypatch):
    monkeypatch.setenv("DAY_ONE_WATCH_SECRET", "a-private-test-signing-secret-long-enough")
    now = [datetime(2026, 11, 29, 12, tzinfo=rookies.WAT)]
    monkeypatch.setattr(rookies, "now", lambda: now[0])
    store = OwnerStore(tmp_path / "watch.db")
    store.create_owner("builder")
    candidate = review.Candidate(url=SOURCE, goal="Read one record", redirect_hosts=REDIRECTS,
                                 execution_hosts=["sandbox.example.com"], effects=["read_sandbox"])
    snapshot = fetch.Snapshot((SOURCE,), "text/markdown", ORIGINAL)
    first = review.record(store, "builder", review.make_plan(candidate, candidate.goal, snapshot), snapshot, None)
    narrowed = review.Consent(review_id=first["review_id"], revision=first["revision"], execution_hosts=[], effects=[])
    approved = review.approve(store, "builder", narrowed)
    key = url_watch.subscribe(store, "builder", approved["revision"])["watch_id"]
    return store, key, now, approved["revision"], candidate


def signed(key, now, event=None):
    body = url_watch.SourceWake(kind="source_change", event_id=event or uuid.uuid4().hex, timestamp=int(now.timestamp()))
    return body, watch.signature_for(key, body, "url-watch")


async def wake(store, key, now):
    return await url_watch.wake(store, key, *signed(key, now))


@pytest.mark.anyio
async def test_cosmetic_refresh_and_material_change_preserve_narrow_policy(enrolled, monkeypatch):
    store, key, now, digest, candidate = enrolled
    received = []
    source = ORIGINAL

    async def download(url, redirects):
        assert (url, redirects) == (SOURCE, REDIRECTS)
        received.append(url)
        return fetch.Snapshot((url,), "text/markdown", source)

    monkeypatch.setattr(fetch, "fetch", download)
    assert (await wake(store, key, now[0]))["state"] == "UNCHANGED"
    assert (await wake(store, key, now[0]))["state"] == "COALESCED"
    now[0] += timedelta(minutes=6)
    source = b"\xef\xbb\xbf" + ORIGINAL.replace(b"\n", b"\r\n")
    assert (await wake(store, key, now[0]))["state"] == "COSMETIC"
    assert review.current_sequence(store, "builder", SOURCE) == 1
    now[0] += timedelta(minutes=6)
    source = CHANGED
    changed = await wake(store, key, now[0])
    assert changed["state"] == "AWAITING_APPROVAL" and changed["review_id"] == 2
    head = url_watch.status(store, "builder", key, review_only=True)
    assert head["plan"]["examples"][0]["text"].startswith("pip install demo")
    assert head["plan"]["policy"] == {"effects": [], "execution_hosts": [], "credential_scope": None}
    assert set(head["plan"]["candidate_package_hosts"]) == {"pypi.org", "files.pythonhosted.org"}
    for _ in range(3):
        assert (await wake(store, key, now[0]))["state"] == "AWAITING_APPROVAL"
    assert len(received) == 3
    status = url_watch.status(store, "builder", key)
    alert, = status["alerts"]
    assert alert["kind"] == "source_changed" and alert["review_id"] == 2
    stamp = int(now[0].timestamp())
    delivery = watch_delivery.claim(store, "builder", stamp)
    assert (delivery.collection, delivery.watch_id, delivery.alert_id) == ("url-watch", key, alert["id"])
    watch_delivery.settle(store, delivery, True, stamp)
    assert url_watch.status(store, "builder", key)["alerts"][0]["delivered_at"] == stamp
    assert watch_delivery.claim(store, "builder", stamp) is None
    assert set(alert["changes"]) >= {"examples", "credential_names_mentioned", "candidate_package_hosts", "referenced_hosts"}
    with pytest.raises(watch.WatchConflict):
        url_watch.subscribe(store, "builder", digest)
    with closing(store.connect()) as db:
        assert db.execute("SELECT count(*) FROM url_approvals").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM requests").fetchone()[0] == 0
    approved = review.approve(store, "builder", review.Consent(review_id=2, revision=head["revision"]))
    assert url_watch.subscribe(store, "builder", approved["revision"])["generation"] == 2
    assert (await wake(store, key, now[0]))["state"] == "UNCHANGED"


@pytest.mark.anyio
@pytest.mark.parametrize("intervention", ["pause", "review", "policy"])
async def test_inflight_refresh_cannot_overwrite_new_owner_state(enrolled, monkeypatch, intervention):
    store, key, now, digest, candidate = enrolled
    entered, resume = asyncio.Event(), asyncio.Event()
    count = 0

    async def download(url, redirects):
        nonlocal count
        count += 1
        entered.set()
        await resume.wait()
        return fetch.Snapshot((url,), "text/markdown", CHANGED)

    monkeypatch.setattr(fetch, "fetch", download)
    checking = asyncio.create_task(wake(store, key, now[0]))
    try:
        await asyncio.wait_for(entered.wait(), 5)
        assert (await wake(OwnerStore(store.path), key, now[0]))["state"] == "COALESCED"
        if intervention == "pause":
            assert url_watch.pause(store, "builder", key)["enabled"] is False
            assert (await wake(store, key, now[0]))["state"] == "PAUSED"
            assert url_watch.subscribe(store, "builder", digest)["generation"] == 3
        elif intervention == "policy":
            head = url_watch.status(store, "builder", key, review_only=True)
            review.approve(store, "builder", review.Consent(review_id=head["review_id"], revision=head["revision"]))
        else:
            updated = fetch.Snapshot((SOURCE,), "text/plain", b"New owner preflight")
            review.record(store, "builder", review.make_plan(candidate, candidate.goal, updated), updated, 1)
    finally:
        resume.set()
    assert (await checking)["state"] == "SUPERSEDED" and count == 1
    assert review.current_sequence(store, "builder", SOURCE) == (2 if intervention == "review" else 1)
    with closing(store.connect()) as db:
        assert db.execute("SELECT count(*) FROM url_reviews WHERE source=?", (CHANGED,)).fetchone()[0] == 0


@pytest.mark.anyio
async def test_interrupted_wake_nonce_clock_rate_and_redirect_hold(enrolled, monkeypatch):
    store, key, now, _, _ = enrolled
    calls = []

    async def redirect(url, hosts):
        calls.append((url, hosts))
        raise fetch.RedirectScopeError("Unreviewed redirect host")

    monkeypatch.setattr(fetch, "fetch", redirect)
    event, signature = signed(key, now[0], "one")
    with pytest.raises(watch.InvalidSignature):
        await url_watch.wake(store, key, event, watch.signature_for(key, event))
    with pytest.raises(watch.InvalidSignature):
        await url_watch.wake(store, key, *signed(key, now[0] - timedelta(minutes=6)))
    begun = url_watch.reserve(store, key, event, signature)
    assert isinstance(begun, url_watch.Refresh)
    reopened = OwnerStore(store.path)
    with pytest.raises(watch.WatchConflict, match="consumed"):
        await url_watch.wake(reopened, key, event, signature)
    now[0] += timedelta(minutes=6)
    assert (await wake(reopened, key, now[0]))["state"] == "REDIRECT_REVIEW_REQUIRED"
    assert url_watch.finish(store, key, event, begun, None, None, False)["state"] == "INTERRUPTED"
    for _ in range(2):
        now[0] += timedelta(minutes=6)
        assert (await wake(store, key, now[0]))["state"] == "REDIRECT_REVIEW_REQUIRED"
    now[0] += timedelta(minutes=6)
    assert (await wake(store, key, now[0]))["state"] == "DEFERRED"
    assert len(calls) == 3
    alert, = url_watch.status(store, "builder", key)["alerts"]
    assert alert["kind"] == "redirect_review_required"
    assert url_watch.status(store, "builder", key, review_only=True)["plan"]["redirect_hosts"] == REDIRECTS
    now[0] += timedelta(days=1)
    assert (await wake(store, key, now[0]))["state"] == "REDIRECT_REVIEW_REQUIRED"


@pytest.mark.anyio
async def test_url_watch_routes_bind_owner_origin_signature_and_stored_url(enrolled, monkeypatch):
    store, key, now, digest, _ = enrolled
    monkeypatch.setenv("DAY_ONE_DB", str(store.path))
    monkeypatch.setenv("DAY_ONE_ORIGIN", ORIGIN)
    calls = []
    async def unavailable(url, hosts):
        calls.append((url, hosts))
        raise fetch.ReviewError("Unavailable")
    monkeypatch.setattr(fetch, "fetch", unavailable)

    def client():
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN})

    async with app.router.lifespan_context(app), client() as visitor, client() as other:
        token = store.create_owner("second")
        assert (await other.post("/api/session", headers={"Authorization": "Bearer " + token})).status_code == 204
        path = "/api/url-watch/" + key
        for suffix in ["", "/review"]:
            assert (await visitor.get(path + suffix)).status_code == 401
            assert (await other.get(path + suffix)).status_code == 404
        assert (await other.delete(path)).status_code == 404
        assert (await other.post("/api/url-watch", json={"revision": digest})).status_code == 404
        event, signature = signed(key, now[0])
        body = event.model_dump()
        assert (await visitor.post(path + "/wake", json=body)).status_code == 401
        mark = {"X-Day-One-Signature": signature}
        for extra in [{"url": SOURCE}, {"redirect_hosts": ["other.example.com"]}, {"effects": ["read_sandbox"]}]:
            assert (await visitor.post(path + "/wake", json={**body, **extra}, headers=mark)).status_code == 422
        assert not calls
        outcome = await visitor.post(path + "/wake", json=body, headers=mark)
        assert outcome.status_code == 200 and outcome.json()["state"] == "FETCH_FAILED"
        assert (await visitor.post(path + "/wake", json=body, headers=mark)).status_code == 409
        assert calls == [(SOURCE, REDIRECTS)]


def test_scheduler_signs_url_watch_route_only(monkeypatch):
    monkeypatch.setenv("DAY_ONE_WATCH_SECRET", "a-private-test-signing-secret-long-enough")
    key = str(uuid.uuid4())
    def handler(request):
        assert request.url.path == f"/api/url-watch/{key}/wake"
        body = url_watch.SourceWake.model_validate_json(request.content)
        assert request.headers["X-Day-One-Signature"] == watch.signature_for(key, body, "url-watch")
        return httpx.Response(200, json={"watch_id": key, "kind": body.kind, "event_id": body.event_id, "state": "UNCHANGED"})
    with httpx.Client(base_url=ORIGIN, transport=httpx.MockTransport(handler)) as client:
        assert watch_wake.send(client, key, "source_change", url_watch=True)["state"] == "UNCHANGED"
        with pytest.raises(ValueError, match="source_change"):
            watch_wake.send(client, key, "nightly", url_watch=True)


def configure_apify(monkeypatch):
    for key, value in {"OWNER": "builder", "URL": SOURCE, "CONNECTION_ID": "conn_test", "DATASET_ID": "Dataset1"}.items():
        monkeypatch.setenv("DAY_ONE_APIFY_WATCH_" + key, value)


@pytest.mark.anyio
async def test_signed_apify_watch_reads_one_pinned_record_and_dedupes_change(enrolled, monkeypatch):
    store, key, now, digest, _ = enrolled
    configure_apify(monkeypatch)
    monkeypatch.setenv("DAY_ONE_DB", str(store.path))
    monkeypatch.setenv("DAY_ONE_ORIGIN", ORIGIN)
    credential = store.create_owner("other")
    session = store.login(credential, "apify-test-other")
    owner_session = uuid.uuid4().hex
    with closing(store.connect()) as db, db:
        db.execute("INSERT INTO sessions VALUES (?,?,?)", (token_digest(owner_session), "builder", int(time.time()) + 3600))

    calls = []
    row = {"url": SOURCE, "markdown": ORIGINAL.decode()}
    response_status = 200

    @asynccontextmanager
    async def get(url, *, allow_redirects, params):
        assert url == "https://api.sprites.dev/v1/gateway/custom_api/conn_test/v2/datasets/Dataset1/items"
        assert not allow_redirects and params == {"limit": "1", "desc": "1", "fields": "url,markdown"}
        calls.append(url)
        payload = json.dumps([row]).encode()
        async def chunks(size):
            yield payload
        yield SimpleNamespace(status=response_status, content_type="application/json", headers={}, content_length=len(payload),
                              content=SimpleNamespace(iter_chunked=chunks))

    @asynccontextmanager
    async def http(**options):
        assert not options["trust_env"] and not options["auto_decompress"]
        assert options["headers"] == {"Accept": "application/json", "Accept-Encoding": "identity"}
        yield SimpleNamespace(get=get)

    async def forbidden(*args):
        pytest.fail("The Apify watch must not fall back to a direct fetch")

    monkeypatch.setattr(url_watch.aiohttp, "ClientSession", http)
    monkeypatch.setattr(fetch, "fetch", forbidden)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN},
    ) as client:
        approval = {"revision": digest, "transport": "apify"}
        client.cookies.set(COOKIE, session)
        assert (await client.post("/api/url-watch", json=approval)).status_code == 404
        client.cookies.set(COOKIE, owner_session)
        subscribed = await client.post("/api/url-watch", json=approval)
        assert subscribed.status_code == 200 and subscribed.json()["generation"] == 2
        assert subscribed.json()["transport"] == "apify"
        path = f"/api/url-watch/{key}"
        body, mark = signed(key, now[0])
        assert (await client.post(path + "/wake", json=body.model_dump())).status_code == 401
        assert not calls
        auth = {"X-Day-One-Signature": mark}
        assert (await client.post(path + "/wake", json=body.model_dump(), headers=auth)).json()["state"] == "UNCHANGED"
        assert (await client.post(path + "/wake", json=body.model_dump(), headers=auth)).status_code == 409
        assert len(calls) == 1
        now[0] += timedelta(minutes=5)
        response_status = 302
        assert (await wake(store, key, now[0]))["state"] == "FETCH_FAILED"
        now[0] += timedelta(minutes=5)
        response_status = 200
        row["url"] = "https://unapproved.example.com/changed"
        assert (await wake(store, key, now[0]))["state"] == "FETCH_FAILED"
        now[0] += timedelta(minutes=5)
        row.update(url=SOURCE, markdown=CHANGED.decode())
        results = await asyncio.gather(*(wake(store, key, now[0]) for _ in range(4)))
        assert all(result["state"] in {"COALESCED", "AWAITING_APPROVAL"} for result in results)
        assert (await wake(store, key, now[0]))["state"] == "AWAITING_APPROVAL"
        assert len(calls) == 4
        status = (await client.get(path)).json()
        assert status["transport"] == "apify" and {r["transport"] for r in status["wakes"]} == {"apify"}
        alert, = status["alerts"]
        assert alert["kind"] == "source_changed" and alert["review_id"] == 2
        assert "Dataset1" not in json.dumps(status)


@pytest.mark.anyio
async def test_apify_configuration_drift_requires_explicit_owner_enrollment(enrolled, monkeypatch):
    store, key, now, digest, _ = enrolled
    configure_apify(monkeypatch)
    assert url_watch.subscribe(store, "builder", digest, "apify")["generation"] == 2
    monkeypatch.setenv("DAY_ONE_APIFY_WATCH_DATASET_ID", "Dataset2")
    assert (await wake(store, key, now[0]))["state"] == "APIFY_UNAVAILABLE"
    with pytest.raises(watch.WatchUnavailable):
        url_watch.subscribe(store, "builder", digest)
    url_watch.pause(store, "builder", key)
    assert url_watch.status(store, "builder", key)["transport"] == "apify"
    assert (await wake(store, key, now[0]))["state"] == "PAUSED"
    assert url_watch.subscribe(store, "builder", digest, "apify")["generation"] == 4
    assert url_watch.subscribe(store, "builder", digest, "direct")["generation"] == 5
    status = url_watch.status(store, "builder", key)
    assert status["transport"] == "direct" and {r["transport"] for r in status["wakes"]} == {"apify"}


@pytest.mark.anyio
async def test_hourly_owner_network_budget_and_per_watch_nonce_budget(enrolled, monkeypatch):
    store, key, now, _, candidate = enrolled
    calls = []
    async def download(url, hosts):
        calls.append(url)
        return fetch.Snapshot((url,), "text/markdown", ORIGINAL)
    monkeypatch.setattr(fetch, "fetch", download)
    monkeypatch.setattr(url_watch, "OWNER_HOURLY_FETCHES", 1)
    assert (await wake(store, key, now[0]))["state"] == "UNCHANGED"
    other = review.Candidate(url="https://other.example.com/start", goal=candidate.goal)
    snapshot = fetch.Snapshot((other.url,), "text/markdown", ORIGINAL)
    first = review.record(store, "builder", review.make_plan(other, other.goal, snapshot), snapshot, None)
    grant = review.approve(store, "builder", review.Consent(review_id=first["review_id"], revision=first["revision"]))
    second = url_watch.subscribe(store, "builder", grant["revision"])["watch_id"]
    assert (await wake(store, second, now[0]))["state"] == "DEFERRED"
    with monkeypatch.context() as limits:
        limits.setattr(watch, "HOURLY_WAKES", 1)
        with pytest.raises(watch.WatchConflict, match="Hourly"):
            await wake(store, key, now[0])
    now[0] += timedelta(hours=1, seconds=1)
    assert (await wake(store, second, now[0]))["state"] == "UNCHANGED"
    assert calls == [SOURCE, other.url]


@pytest.mark.anyio
async def test_controller_exit_and_concurrent_signed_recovery_create_one_review(enrolled, monkeypatch):
    store, key, now, _, _ = enrolled
    child = """
import asyncio, os, sys
from datetime import datetime
import httpx
from app import url_watch, watch
from app.docs_ingestion import fetch
from app.main import app
from app.orchestrator import rookies
os.environ['DAY_ONE_DB'] = sys.argv[1]
key, stamp = sys.argv[2], datetime.fromisoformat(sys.argv[3])
rookies.now = lambda: stamp
async def stop_controller(url, redirects):
    os._exit(43)
fetch.fetch = stop_controller
wake = url_watch.SourceWake(kind='source_change', event_id='original', timestamp=int(stamp.timestamp()))
async def check():
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url='https://dayone.test'
    ) as client:
        response = await client.post('/api/url-watch/' + key + '/wake', json=wake.model_dump(),
                                     headers={'X-Day-One-Signature': watch.signature_for(key, wake, 'url-watch')})
        response.raise_for_status()
asyncio.run(check())
"""
    result = subprocess.run([sys.executable, "-c", child, str(store.path), key, now[0].isoformat()], timeout=10)
    assert result.returncode == 43
    restarted = OwnerStore(store.path)
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def download(url, redirects):
        calls.append((url, redirects))
        entered.set()
        await release.wait()
        return fetch.Snapshot((url,), "text/markdown", CHANGED)

    monkeypatch.setattr(fetch, "fetch", download)
    now[0] += timedelta(seconds=url_watch.FETCH_LEASE - 1)
    assert url_watch.status(restarted, "builder", key)["wakes"][0]["state"] == "FETCHING"
    assert (await wake(restarted, key, now[0]))["state"] == "COALESCED"
    now[0] += timedelta(seconds=1)
    before = url_watch.status(restarted, "builder", key)
    assert next(w for w in before["wakes"] if w["event_id"] == "original")["state"] == "INTERRUPTED"
    with pytest.raises(watch.WatchConflict, match="consumed"):
        await url_watch.wake(restarted, key, *signed(key, now[0], "original"))
    monkeypatch.setenv("DAY_ONE_DB", str(store.path))
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN,
    ) as client:
        async def signed_post():
            body, signature = signed(key, now[0])
            response = await client.post(f"/api/url-watch/{key}/wake", json=body.model_dump(),
                                         headers={"X-Day-One-Signature": signature})
            assert response.status_code == 200
            return response.json()

        checks = [asyncio.create_task(signed_post()) for _ in range(4)]
        try:
            await asyncio.wait_for(entered.wait(), 5)
            assert calls == [(SOURCE, REDIRECTS)]
        finally:
            release.set()
        outcomes = await asyncio.gather(*checks)
    assert all(r["state"] in {"COALESCED", "AWAITING_APPROVAL"} for r in outcomes)
    assert calls == [(SOURCE, REDIRECTS)]
    after = url_watch.status(OwnerStore(store.path), "builder", key)
    recovery, = [w for w in after["wakes"] if w["retry_of"]]
    assert recovery["retry_of"] == "original" and recovery["state"] == "AWAITING_APPROVAL"
    assert len(after["alerts"]) == 1 and after["alerts"][0]["review_id"] == recovery["review_id"]
    with closing(store.connect()) as db:
        assert db.execute("SELECT sum(attempted) FROM url_watch_wakes").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM url_reviews").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM requests").fetchone()[0] == 0


@pytest.mark.anyio
async def test_late_fetch_and_repeated_finalization_preserve_committed_receipt(enrolled, monkeypatch):
    store, key, now, _, _ = enrolled
    entered, release = asyncio.Event(), asyncio.Event()
    calls = 0

    async def download(url, redirects):
        nonlocal calls
        calls += 1
        if calls == 1:
            entered.set()
            await release.wait()
            return fetch.Snapshot((url,), "text/plain", b"obsolete response")
        return fetch.Snapshot((url,), "text/markdown", CHANGED)

    monkeypatch.setattr(fetch, "fetch", download)
    old = asyncio.create_task(wake(store, key, now[0]))
    try:
        await asyncio.wait_for(entered.wait(), 5)
        restarted = OwnerStore(store.path)
        now[0] += timedelta(seconds=url_watch.FETCH_LEASE)
        with closing(store.connect()) as db:
            refresh = url_watch.current(db, url_watch.owned(db, "builder", key))
        body, signature = signed(key, now[0])
        winning = await url_watch.wake(restarted, key, body, signature)
        assert winning["state"] == "AWAITING_APPROVAL"
        again = url_watch.finish(restarted, key, body, refresh, None, None, False)
        assert again == winning
    finally:
        release.set()
    assert (await old)["state"] == "INTERRUPTED"
    output = url_watch.status(store, "builder", key)
    assert len(output["alerts"]) == 1
    assert url_watch.status(store, "builder", key, review_only=True)["plan"]["source_sha256"] == winning["source_sha256"]
    with closing(store.connect()) as db:
        assert db.execute("SELECT count(*) FROM url_reviews WHERE source=?", (b"obsolete response",)).fetchone()[0] == 0


@pytest.mark.anyio
async def test_interrupted_retry_waits_for_regular_slot_and_honors_network_quota(enrolled, monkeypatch):
    store, key, now, _, _ = enrolled
    async def download(url, redirects):
        return fetch.Snapshot((url,), "text/markdown", ORIGINAL)

    monkeypatch.setattr(fetch, "fetch", download)
    assert isinstance(url_watch.reserve(store, key, *signed(key, now[0])), url_watch.Refresh)
    now[0] += timedelta(seconds=url_watch.FETCH_LEASE)
    with monkeypatch.context() as limits:
        limits.setattr(url_watch, "DAILY_FETCHES", 1)
        assert (await wake(store, key, now[0]))["state"] == "DEFERRED"
    assert isinstance(url_watch.reserve(store, key, *signed(key, now[0])), url_watch.Refresh)
    now[0] += timedelta(seconds=url_watch.FETCH_LEASE)
    assert (await wake(OwnerStore(store.path), key, now[0]))["state"] == "DEFERRED"
    now[0] += timedelta(seconds=url_watch.MIN_FETCH_INTERVAL - url_watch.FETCH_LEASE)
    assert (await wake(store, key, now[0]))["state"] == "UNCHANGED"
    wakes = url_watch.status(store, "builder", key)["wakes"]
    assert len([r for r in wakes if r["retry_of"]]) == 1


@pytest.mark.anyio
async def test_source_review_page_holds_new_permissions_and_resumes_monitoring(tmp_path, monkeypatch):
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "watch-review.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", ORIGIN)
    monkeypatch.setenv("DAY_ONE_WATCH_SECRET", "a-private-test-signing-secret-long-enough")
    source = ORIGINAL

    async def fetch_guide(url, redirects):
        return fetch.Snapshot((url,), "text/markdown", source)

    monkeypatch.setattr(fetch, "fetch", fetch_guide)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
    ) as client:
        credential = app.state.owners.create_owner("maintainer")
        await client.post("/api/session", headers={"Authorization": "Bearer " + credential})
        plan = (await client.post("/api/preflight", json={"url": SOURCE, "goal": "Read a record"})).json()
        approved = (await client.post("/api/approvals", json={
            "revision": plan["revision"], "review_id": plan["review_id"],
        })).json()
        target = (await client.post("/api/url-watch", json={"revision": approved["revision"]})).json()["watch_id"]
        path = "/app/watches/source/" + target
        assert 'id="approve-monitoring"' not in (await client.get(path)).text
        source = CHANGED
        assert (await wake(app.state.owners, target, rookies.now()))["state"] == "AWAITING_APPROVAL"
        page = await client.get(path)
        assert "Approve source-only monitoring" in page.text and "candidate package hosts" in page.text
        head = (await client.get("/api/url-watch/" + target + "/review")).json()
        assert f'data-revision="{head["revision"]}"' in page.text
        approved = (await client.post("/api/approvals", json={
            "revision": head["revision"], "review_id": head["review_id"],
            "execution_hosts": [], "effects": [], "allow_reviewed_credential": False,
        })).json()
        assert approved["policy"]["execution_hosts"] == [] and approved["policy"]["effects"] == []
        result = await client.post("/api/url-watch", json={"revision": approved["revision"]})
        assert result.is_success and result.json()["generation"] == 2
        assert 'id="approve-monitoring"' not in (await client.get(path)).text
        await client.delete("/api/session")
        assert (await client.get(path)).status_code == 401
