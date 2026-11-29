import argparse
import asyncio
import getpass
import json
import os
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import httpx

from app.api.owner import COOKIE
from app.auth import database_path
from app.connectors import ollama
from app.orchestrator import fixture
from app.verifier import audit, experiment, packet, replay


def expected_baseline(report, key, plan):
    events = [e for e in report["events"] if e["attempt"] == report["attempt"]]
    steps = [e["payload"] for e in events if e["kind"] == "step"]
    return (report["request_key"] == key and report["plan"] == plan and report["revision"] == fixture.revision(plan)
            and report["state"] == "FAILED" and len(steps) == 1 and steps[0].get("step") == "calculate"
            and type(steps[0].get("exit_code")) is int and steps[0]["exit_code"] != 0
            and steps[0].get("diagnostic") == fixture.MISSING_SDK
            and events[-1]["kind"] == "finished" and events[-1]["payload"] == {"oracle": plan["oracle"], "matched": False})


def saved_experiment(path, key, request_key):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute(
            """SELECT e.receipt FROM owner_requests r
               LEFT JOIN fixture_experiments e ON e.request_id=r.request_id
               WHERE r.request_id=? AND r.idempotency_key=?""", (key, request_key),
        ).fetchone()
    if row is None:
        raise audit.AuditError("owner_request_missing_from_database")
    if row[0] is None:
        return None
    receipt = json.loads(row[0])
    if not isinstance(receipt, dict) or receipt.get("repair_mode") != "fly-ollama":
        raise audit.AuditError("saved_experiment_is_not_native")
    return receipt


def verify_native(path, key, receipt):
    try:
        if receipt.get("repair_mode") != "fly-ollama" or receipt.get("verdict") != "VERIFIED_REPAIR":
            raise audit.AuditError("native_repair_not_verified")
        plan, stored, _ = audit.read_snapshot(path, key)
        if stored != receipt:
            raise audit.AuditError("returned_receipt_differs_from_database")
        unsealed = {k: v for k, v in stored.items() if k != "native_receipt_sha256"}
        if stored.get("native_receipt_sha256") != fixture.revision({"request_id": key, "receipt": unsealed}):
            raise audit.AuditError("native_receipt_checksum_mismatch")
        call = stored["connector"]
        body = ollama.request_body(call["model"], experiment.repair_evidence(plan))
        controls = call["comparison_controls"]
        if (stored["proposal"]["source"] != "fly-ollama"
                or stored["proposal"]["operation"] != packet.source_operation(plan, call["decision"])
                or call["input_sha256"] != packet.sha256(json.dumps(body, sort_keys=True))
                or not re.fullmatch(r"[0-9a-f]{64}", call["response_sha256"])
                or controls["lane"] != "repair_after_reproduction"
                or controls["messages_sha256"] != fixture.revision(body["messages"])
                or controls["action_schema_sha256"] != fixture.revision(ollama.DECISION.json_schema())
                or controls["parameters"] != {k: body[k] for k in ("stream", "temperature", "max_tokens")}):
            raise audit.AuditError("native_provider_evidence_mismatch")
        digest = stored["packet_sha256"]
        document = {**packet.content(key, plan, stored), "sha256": digest}
        fresh = replay.replay(document, digest)
        if fresh["verdict"] != "VERIFIED_REPAIR":
            raise audit.AuditError("independent_replay_failed")
        return {"verdict": "VERIFIED_NATIVE_REPAIR", "scope": "private-owned-calculator", "packet_sha256": digest,
                "replay_arms": {name: arm["status"] for name, arm in fresh["arms"].items()}}
    except audit.AuditError as error:
        return {"verdict": "INCONCLUSIVE", "reason": str(error)}
    except packet.PacketUnavailable:
        return {"verdict": "INCONCLUSIVE", "reason": "packet_integrity_or_replay_failed"}
    except (AttributeError, KeyError, IndexError, TypeError, ValueError, sqlite3.Error, OSError, RecursionError):
        return {"verdict": "INCONCLUSIVE", "reason": "missing_or_invalid_native_evidence"}


async def qualify(client: httpx.AsyncClient, credential: str, request_key: str, *, db_path: Path | None = None) -> dict:
    login = await client.post("/api/session", headers={"Authorization": f"Bearer {credential}"})
    login.raise_for_status()
    session = {"Cookie": f"{COOKIE}={login.cookies[COOKIE]}"}

    async def post(route, body=None):
        response = await client.post(route, json=body, headers=session)
        response.raise_for_status()
        return response.json()

    try:
        draft = await post("/api/preflight", {"guide": "incomplete"})
        plan = draft["plan"]
        if plan != fixture.preview("incomplete") or fixture.revision(plan) != draft["revision"]:
            raise ValueError("Unexpected fixture in preflight")
        await post("/api/approvals", {"guide": "incomplete", "revision": draft["revision"]})
        request = await post("/api/requests", {"revision": draft["revision"], "idempotency_key": request_key})
        key = request["request_id"]
        path = "/api/requests/" + key
        baseline_response = await client.get(path, headers=session)
        baseline_response.raise_for_status()
        baseline = baseline_response.json()
        if baseline["state"] in {"QUEUED", "RUNNING"}:
            baseline = await post(path + "/run")
        if not expected_baseline(baseline, key, plan):
            return {"request_id": key, "qualification": {"verdict": "INCONCLUSIVE", "reason": "expected_baseline_missing"}}
        evidence_path = db_path if db_path is not None else database_path()
        try:
            receipt = saved_experiment(evidence_path, key, request_key)
            if receipt is None:
                try:
                    receipt = await post(path + "/experiment", {"allow_fixture_install": True, "repair_mode": "fly-ollama"})
                except httpx.TransportError:
                    receipt = saved_experiment(evidence_path, key, request_key)
                    if receipt is None:
                        raise audit.AuditError("experiment_response_unavailable") from None
        except audit.AuditError as error:
            return {"request_id": key, "qualification": {"verdict": "INCONCLUSIVE", "reason": str(error)}}
        except (OSError, sqlite3.Error, ValueError, RecursionError):
            return {"request_id": key, "qualification": {"verdict": "INCONCLUSIVE", "reason": "evidence_database_unavailable"}}
        except httpx.HTTPStatusError as error:
            if error.response.status_code != 409:
                raise
            detail = error.response.json()["detail"]
            reason = "connector_dispatch_without_receipt" if detail.startswith("Previous connector dispatch") else "experiment_conflict"
            return {"request_id": key, "qualification": {"verdict": "INCONCLUSIVE", "reason": reason, "detail": detail}}
        verified = await asyncio.to_thread(verify_native, evidence_path, key, receipt)
        return {"request_id": key, "qualification": verified, "experiment": receipt}
    finally:
        await client.delete("/api/session", headers=session)


async def main():
    parser = argparse.ArgumentParser(description="Check one native connector repair on the owned fixture")
    parser.add_argument("--request-key", required=True)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=database_path(), help="Mentor service database used to verify durable evidence")
    args = parser.parse_args()
    origin = f"http://127.0.0.1:{args.port}"
    credential = os.environ.get("DAY_ONE_OWNER_CREDENTIAL") or getpass.getpass("Day One owner credential: ")
    try:
        async with httpx.AsyncClient(base_url=origin, headers={"Origin": origin}, trust_env=False, timeout=100) as client:
            receipt = await qualify(client, credential, args.request_key, db_path=args.db)
    except (ValueError, httpx.HTTPError) as error:
        parser.exit(2, f"Qualification failed: {error}\n")
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["qualification"]["verdict"] == "VERIFIED_NATIVE_REPAIR" else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
