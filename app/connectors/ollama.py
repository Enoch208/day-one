import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Insert(Action):
    action: Literal["insert_before"]
    anchor: Literal["calculate"]
    step: Literal["install-sdk"]


class Stop(Action):
    action: Literal["stop"]


DECISION = TypeAdapter(Annotated[Insert | Stop, Field(discriminator="action")])
SYSTEM = (
    "Review a failed quickstart for an owned calculator fixture. Only the listed operations "
    "are permitted. Propose one insertion immediately before the failing step, or abstain. "
    'Return only one JSON object: {"action":"insert_before","anchor":"calculate","step":"install-sdk"} '
    'or {"action":"stop"}. Use stop if the evidence does not support the insertion.'
)


class ConnectorConfigError(ValueError):
    pass


@dataclass(frozen=True)
class OllamaRepair:
    connection_id: str
    model: str

    @classmethod
    def configured(cls, *, secondary=False):
        name = "DAY_ONE_OLLAMA_SECOND_CONNECTION_ID" if secondary else "DAY_ONE_OLLAMA_CONNECTION_ID"
        connection = os.environ.get(name, "")
        model = os.environ.get("DAY_ONE_OLLAMA_MODEL", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", connection):
            raise ConnectorConfigError(f"Set {name} to the native connection ID")
        if secondary and connection == os.environ.get("DAY_ONE_OLLAMA_CONNECTION_ID"):
            raise ConnectorConfigError("The second Rookie needs its own native connection")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,127}", model):
            raise ConnectorConfigError("Set DAY_ONE_OLLAMA_MODEL to an available model")
        return cls(connection, model)

    def propose(self, evidence: dict) -> dict:
        body = {
            "model": self.model, "stream": False, "temperature": 0, "max_tokens": 512,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(evidence, sort_keys=True)},
            ],
        }
        receipt = {
            "provider": "fly-ollama", "model": self.model, "started_at": datetime.now(UTC).isoformat(),
            "input_sha256": hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(),
        }
        started = time.monotonic()
        url = f"https://api.sprites.dev/v1/gateway/ollama/{self.connection_id}/v1/chat/completions"
        try:
            with httpx.Client(timeout=httpx.Timeout(30, connect=5), trust_env=False) as client:
                with client.stream("POST", url, json=body, headers={"Accept-Encoding": "identity"}) as response:
                    receipt["http_status"] = response.status_code
                    response.raise_for_status()
                    payload = bytearray()
                    for chunk in response.iter_bytes():
                        if len(payload) + len(chunk) > 65536 or time.monotonic() - started > 45:
                            raise ValueError("Invalid completion")
                        payload.extend(chunk)
            receipt["response_sha256"] = hashlib.sha256(payload).hexdigest()
            envelope = json.loads(payload)
            if not isinstance(envelope, dict):
                raise ValueError("Invalid completion")
            choice = envelope["choices"][0]
            if choice["finish_reason"] != "stop":
                raise ValueError("Invalid completion")
            decision = DECISION.validate_json(choice["message"]["content"])
            receipt.update(outcome="accepted", decision=decision.model_dump())
        except httpx.TimeoutException:
            receipt["outcome"] = "timeout"
        except httpx.HTTPError:
            receipt["outcome"] = "gateway_error"
        except (IndexError, KeyError, TypeError, ValueError, RecursionError):
            receipt["outcome"] = "invalid_reply"
        receipt["duration_ms"] = round((time.monotonic() - started) * 1000)
        return receipt
