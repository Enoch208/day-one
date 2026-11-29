import hashlib
import json
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.templating import Jinja2Templates

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")
FILE = Path(__file__).resolve().parents[2] / "targets/release_evidence.json"
HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


def reviewed():
    expected = os.getenv("DAY_ONE_PROOF_SHA256")
    if not expected:
        return None
    try:
        raw = FILE.read_bytes()
    except OSError:
        return None
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected:
        return None
    data = json.loads(raw)
    return {**data, "artifact_sha256": digest}


def require_proof():
    evidence = reviewed()
    if evidence is None:
        raise HTTPException(404, "Evidence unavailable", headers=HEADERS)
    return evidence


@router.get("/proof", response_class=HTMLResponse)
def proof(request: Request):
    return templates.TemplateResponse(request, "proof.html", {"page": "proof", "evidence": require_proof()}, headers=HEADERS)


@router.get("/proof.json")
def proof_json():
    return JSONResponse(require_proof(), headers=HEADERS)


STARTER = Path(__file__).resolve().parents[2] / "targets/hero/pyyaml-starter.zip"


@router.get("/proof/pyyaml-starter.zip")
def hero_starter():
    hero = require_proof().get("hero")
    try:
        data = STARTER.read_bytes()
    except OSError:
        data = None
    if not hero or data is None or hashlib.sha256(data).hexdigest() != hero["starter_sha256"]:
        raise HTTPException(404, "Starter unavailable", headers=HEADERS)
    return Response(data, media_type="application/zip", headers={
        **HEADERS, "Content-Disposition": 'attachment; filename="pyyaml-quickstart-verified.zip"'})


@router.get("/connected", response_class=HTMLResponse)
def connected(request: Request):
    return templates.TemplateResponse(
        request, "connected.html", {"page": "connected", "evidence": require_proof()}, headers=HEADERS,
    )
