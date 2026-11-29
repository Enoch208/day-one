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

from app.orchestrator.fixture import revision


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Insert(Action):
    action: Literal["insert_before"]
    anchor: Literal["calculate"]
    step: Literal["install-sdk"]


class Stop(Action):
    action: Literal["stop"]


DECISION = TypeAdapter(Annotated[Insert | Stop, Field(discriminator="action")])
COMPLETION_LIMITS = {"model_calls": 1, "request_timeout_seconds": 30, "connect_timeout_seconds": 5,
                     "stream_deadline_seconds": 45, "max_reply_bytes": 65536}
SYSTEM = (
    "Review a failed quickstart for an owned calculator fixture. Only the listed operations "
    "are permitted. Propose one insertion immediately before the failing step, or abstain. "
    'Return only one JSON object: {"action":"insert_before","anchor":"calculate","step":"install-sdk"} '
    'or {"action":"stop"}. Use stop if the evidence does not support the insertion.'
)


class ConnectorConfigError(ValueError):
    pass


def request_body(model, evidence):
    return {
        "model": model, "stream": False, "temperature": 0, "max_tokens": 512,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps(evidence, sort_keys=True)},
        ],
    }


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
        return self.complete(request_body(self.model, evidence), "repair_after_reproduction")

    def complete(self, body, lane):
        if body["model"] != self.model:
            raise ConnectorConfigError("Completion does not match the selected model")
        limits = dict(COMPLETION_LIMITS)
        receipt = {
            "comparison_controls": {
                "lane": lane, "messages_sha256": revision(body["messages"]),
                "action_schema_sha256": revision(DECISION.json_schema()),
                "parameters": {key: body[key] for key in ("stream", "temperature", "max_tokens", "seed", "reasoning_effort") if key in body}, "limits": limits,
            },
            "provider": "fly-ollama", "model": self.model, "started_at": datetime.now(UTC).isoformat(),
            "input_sha256": hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(),
        }
        started = time.monotonic()
        url = f"https://api.sprites.dev/v1/gateway/ollama/{self.connection_id}/v1/chat/completions"
        try:
            with httpx.Client(timeout=httpx.Timeout(limits["request_timeout_seconds"], connect=limits["connect_timeout_seconds"]), trust_env=False) as client:
                with client.stream("POST", url, json=body, headers={"Accept-Encoding": "identity"}) as response:
                    receipt["http_status"] = response.status_code
                    response.raise_for_status()
                    payload = bytearray()
                    for chunk in response.iter_bytes():
                        if len(payload) + len(chunk) > limits["max_reply_bytes"] or time.monotonic() - started > limits["stream_deadline_seconds"]:
                            raise ValueError("Invalid completion")
                        payload.extend(chunk)
            receipt["response_sha256"] = hashlib.sha256(payload).hexdigest()
            envelope = json.loads(payload)
            if not isinstance(envelope, dict):
                raise ValueError("Invalid completion")
            served = envelope.get("model")
            if isinstance(served, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,127}", served):
                receipt["served_model"] = served
            usage = envelope.get("usage")
            if isinstance(usage, dict):
                receipt["usage"] = {key: usage[key] for key in ("prompt_tokens", "completion_tokens", "total_tokens")
                                    if type(usage.get(key)) is int and usage[key] >= 0}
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
