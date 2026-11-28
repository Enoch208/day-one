import argparse
import asyncio
import getpass
import json
import os
import sys

import httpx

from app.api.owner import COOKIE


async def qualify(client: httpx.AsyncClient, credential: str, request_key: str) -> dict:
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
        if (plan["guide"], plan["profile"], plan["steps"]) != ("incomplete", "local-calculator-v1", ["calculate"]):
            raise ValueError("Unexpected fixture in preflight")
        await post("/api/approvals", {"guide": "incomplete", "revision": draft["revision"]})
        request = await post("/api/requests", {"revision": draft["revision"], "idempotency_key": request_key})
        path = "/api/requests/" + request["request_id"]
        baseline = await post(path + "/run")
        if baseline["state"] != "FAILED":
            raise ValueError("The controlled baseline did not reproduce its expected failure")
        receipt = await post(path + "/experiment", {"allow_fixture_install": True, "repair_mode": "fly-ollama"})
        return {"request_id": request["request_id"], "experiment": receipt}
    finally:
        await client.delete("/api/session", headers=session)


async def main():
    parser = argparse.ArgumentParser(description="Check one native connector repair on the owned fixture")
    parser.add_argument("--request-key", required=True)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    origin = f"http://127.0.0.1:{args.port}"
    credential = os.environ.get("DAY_ONE_OWNER_CREDENTIAL") or getpass.getpass("Day One owner credential: ")
    try:
        async with httpx.AsyncClient(base_url=origin, headers={"Origin": origin}, trust_env=False, timeout=100) as client:
            receipt = await qualify(client, credential, args.request_key)
    except (ValueError, httpx.HTTPError) as error:
        parser.exit(2, f"Qualification failed: {error}\n")
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["experiment"]["verdict"] == "VERIFIED_REPAIR" else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
