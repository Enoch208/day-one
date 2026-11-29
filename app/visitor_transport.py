"""The public site can request a reviewed quickstart, with no Fly control credential."""
import asyncio
import base64
import hashlib
import json
import os
import re
import secrets
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from app.docs_ingestion.fetch import ReviewError

RUN_SECONDS = 90


def failure_reason(context, error):
    # Class names come from the trusted controller process. Exception messages,
    # HTTP requests, subprocess arguments and response bodies can contain secrets.
    classes = [type(error).__name__]
    if error.__cause__ is not None:
        classes.append(type(error.__cause__).__name__)
    if isinstance(error, httpx.HTTPStatusError):
        context += f" (HTTP {error.response.status_code})"
    return f"{context} [{', '.join(classes)}]"


def plan_digest(example):
    content = json.dumps(asdict(example), sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(content).hexdigest()


def access_key():
    token = os.environ.get("DAY_ONE_VISITOR_CONTROLLER_KEY", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", token):
        raise ValueError("Configure a random controller key of at least 32 bytes, encoded as base64url")
    return token


@dataclass(frozen=True, repr=False)
class ControllerClient:
    origin: str
    socket: str | None
    key: str

    @classmethod
    def from_environment(cls):
        socket = os.getenv("DAY_ONE_VISITOR_CONTROLLER_SOCKET")
        origin = os.getenv("DAY_ONE_VISITOR_CONTROLLER_ORIGIN")
        gateway = os.getenv("DAY_ONE_VISITOR_CONTROLLER_CONNECTOR")
        if gateway:
            if socket or origin or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", gateway):
                raise ValueError("Configure one controller transport with a valid Fly connector ID")
            return cls("https://api.sprites.dev/v1/gateway/custom_api/" + gateway, None, access_key())
        if socket and not origin and Path(socket).is_absolute():
            return cls("http://controller", socket, access_key())
        if origin and not socket:
            url = urlsplit(origin)
            if (url.scheme == "https" and url.hostname and url.username is None and url.password is None
                    and url.path in ("", "/") and not url.query and not url.fragment):
                return cls(origin.rstrip("/"), None, access_key())
        raise ValueError("Configure one private controller socket or HTTPS origin")

    def run(self, example, update, *, judge_invite=False):
        try:
            return asyncio.run(self.receive(example, update, judge_invite=judge_invite))
        except TimeoutError as error:
            return {"label": "INCONCLUSIVE", "reason": failure_reason("The run reached its 90-second deadline", error)}, None

    async def receive(self, example, update, *, judge_invite=False):
        request = {
            "request_id": secrets.token_hex(16),
            "url": example.source_url, "snapshot": example.snapshot,
            "blocks": list(example.anchors), "plan": plan_digest(example),
            "expires": int(time.time()) + RUN_SECONDS,
        }
        if judge_invite:
            request["judge_invite"] = True
        transport = httpx.AsyncHTTPTransport(uds=self.socket) if self.socket else None
        # The private Fly URL uses Authorization at the edge. Keep the application's
        # independent credential in a different header when using the gateway.
        hosted = self.origin.startswith("https://api.sprites.dev/v1/gateway/")
        header = "X-Day-One-Authorization" if hosted else "Authorization"
        headers = {header: "Bearer " + self.key, "Accept-Encoding": "identity"}
        url = self.origin + "/run"
        async with asyncio.timeout(RUN_SECONDS), httpx.AsyncClient(
            transport=transport, trust_env=False, timeout=httpx.Timeout(90, connect=12),
        ) as client:
            if hosted:
                update("Connecting to the hosted judge")
                await self.ready(client, url, headers, request["request_id"])
            saw_frame = False

            def progress(label):
                nonlocal saw_frame
                saw_frame = True
                update(label)

            try:
                return await self.submit(client, url, headers, request, progress)
            except httpx.TransportError:
                if not hosted or saw_frame:
                    raise
                # A lost acknowledgement can follow a successful POST. Check the
                # durable admission before retrying and reuse the original ID.
                if await self.ready(client, url, headers, request["request_id"]):
                    raise
                update("Reconnecting before the first controller admission")
                return await self.submit(client, url, headers, request, progress)

    @staticmethod
    async def ready(client, url, headers, request_id):
        for attempt in range(3):
            try:
                response = await client.get(url, headers={**headers, "X-Day-One-Request": request_id},
                                            timeout=httpx.Timeout(10, connect=8))
                response.raise_for_status()
                admitted = response.json()["admitted"]
                if type(admitted) is not bool:
                    raise ValueError("Invalid controller readiness response")
                return admitted
            except (httpx.TransportError, httpx.HTTPStatusError) as error:
                if (attempt == 2 or isinstance(error, httpx.HTTPStatusError)
                        and error.response.status_code not in {502, 503, 504}):
                    raise
                await asyncio.sleep(attempt + 0.5)

    @staticmethod
    async def submit(client, url, headers, request, update):
        async with client.stream("POST", url, json=request, headers=headers) as response:
            response.raise_for_status()
            total = 0
            buffer = bytearray()
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > 2_000_000:
                    raise ReviewError("Controller response exceeded its limit")
                buffer.extend(chunk)
                while (end := buffer.find(b"\n")) >= 0:
                    frame = json.loads(buffer[:end])
                    del buffer[:end + 1]
                    if "stage" in frame:
                        update(frame["stage"])
                    else:
                        return frame["receipt"], base64.b64decode(frame["starter"], validate=True) or None
        raise httpx.RemoteProtocolError("Controller stream ended without a receipt")
