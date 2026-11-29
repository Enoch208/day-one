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

    def run(self, example, update):
        try:
            return asyncio.run(self.receive(example, update))
        except TimeoutError:
            return {"label": "INCONCLUSIVE", "reason": "The run reached its 90-second deadline"}, None

    async def receive(self, example, update):
        request = {
            "request_id": secrets.token_hex(16),
            "url": example.source_url, "snapshot": example.snapshot,
            "blocks": list(example.anchors), "plan": plan_digest(example),
            "expires": int(time.time()) + RUN_SECONDS,
        }
        transport = httpx.AsyncHTTPTransport(uds=self.socket) if self.socket else None
        # The private Fly URL uses Authorization at the edge. Keep the application's
        # independent credential in a different header when using the gateway.
        header = "X-Day-One-Authorization" if self.origin.startswith("https://api.sprites.dev/v1/gateway/") else "Authorization"
        headers = {header: "Bearer " + self.key, "Accept-Encoding": "identity"}
        async with asyncio.timeout(RUN_SECONDS), httpx.AsyncClient(
            transport=transport, trust_env=False, timeout=httpx.Timeout(90, connect=4),
        ) as client:
            async with client.stream("POST", self.origin + "/run", json=request, headers=headers) as response:
                if response.status_code != 200:
                    raise ReviewError("The private run controller is unavailable")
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
        raise ReviewError("The private controller disconnected before returning a receipt")
