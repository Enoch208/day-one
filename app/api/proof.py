import ast
import hashlib
import io
import json
import os
import zipfile
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.templating import Jinja2Templates

from app import markdown_quickstart, quickstart_inputs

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
    data = original_starter(require_proof().get("hero"))
    return download(data, "pyyaml-quickstart-verified.zip")


def original_starter(hero):
    try:
        data = STARTER.read_bytes()
    except OSError:
        data = None
    if not hero or data is None or hashlib.sha256(data).hexdigest() != hero["starter_sha256"]:
        raise HTTPException(404, "Starter unavailable", headers=HEADERS)
    return data


def download(data, filename):
    return Response(data, media_type="application/zip", headers={
        **HEADERS, "Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/connected", response_class=HTMLResponse)
def connected(request: Request):
    return templates.TemplateResponse(
        request, "connected.html", {"page": "connected", "evidence": require_proof()}, headers=HEADERS,
    )

SDK = Literal["pyyaml", "markdown"]
OFFLINE_DIGESTS = {
    "pyyaml": "ff9d738b81dca0544689d1c184cf24404955acfef9c8e729800f68ed03c9a587",
    "markdown": "6e543868d4eb0f2c66fb9641741a725313eab43c7bdf8ed4c0d8650061fc36ee",
}


def require_sdk(sdk, evidence):
    if sdk == "pyyaml":
        hero = evidence.get("hero", {})
        if hero.get("starter_sha256") == "4ddee15da4ca0f016fe384a064387022d9c75f20744673ff90dc7abcd09b73f5":
            return
    elif evidence.get("markdown", {}).get("dependency") == "markdown-it-py " + markdown_quickstart.REVIEWED_VERSION:
        return
    raise HTTPException(404, "Quickstart unavailable", headers=HEADERS)


@router.get("/proof/quickstarts/{sdk}/starter.zip")
def offline_starter(sdk: SDK):
    require_sdk(sdk, require_proof())
    return download(offline_bytes(sdk), f"{sdk}-offline.zip")


def offline_bytes(sdk):
    try:
        data = (STARTER.parent / f"{sdk}-offline.zip").read_bytes()
    except OSError:
        data = b""
    if hashlib.sha256(data).hexdigest() != OFFLINE_DIGESTS[sdk]:
        raise HTTPException(404, "Offline starter unavailable", headers=HEADERS)
    return data


@router.get("/proof/quickstarts/{sdk}", response_class=HTMLResponse)
def replay_quickstart(request: Request, sdk: SDK, run: bool = False):
    evidence = require_proof()
    require_sdk(sdk, evidence)
    result = None
    baseline = None
    if run and sdk == "pyyaml":
        import yaml
        hero = evidence["hero"]
        # Read only the literal argument in the checksum-bound Studio artifact.
        with zipfile.ZipFile(io.BytesIO(original_starter(hero))) as starter:
            assignment = ast.parse(starter.read("example.py")).body[1]
        sample = ast.literal_eval(assignment.value.args[0])
        try:
            yaml.load(sample)
        except TypeError as error:
            baseline = f"TypeError: {error}"
        output = repr(yaml.safe_load(sample))
        result = {"output": output, "passed": yaml.__version__ == hero["version"] and
                  baseline == hero["diagnostic"] and output == hero["documented_output"]}
    elif run:
        receipt = markdown_quickstart.run()
        result = {"output": receipt.get("actual_html") or receipt.get("reason"),
                  "passed": receipt["status"] == "PASS" and
                  receipt["output_sha256"] == evidence["markdown"]["output_sha256"]}
    return replay_page(request, sdk, evidence, result=result, baseline=baseline)


def replay_page(request, sdk, evidence, **context):
    return templates.TemplateResponse(request, "quickstart_replay.html", {
        "sdk": sdk, "evidence": evidence, **context,
        "markdown_example": markdown_quickstart.INPUT, "markdown_output": markdown_quickstart.EXPECTED,
    }, headers=HEADERS)


def reviewed_report(name, digest):
    try:
        report = (STARTER.parent / name).read_bytes()
    except OSError:
        report = b""
    if hashlib.sha256(report).hexdigest() != digest:
        raise HTTPException(404, "Evaluation unavailable", headers=HEADERS)
    return Response(report, media_type="application/json", headers=HEADERS)


@router.get("/proof/pyyaml-watch.json")
def pyyaml_watch():
    require_sdk("pyyaml", require_proof())
    return reviewed_report("pyyaml-watch.json", "5f396656305a0490c8a0069cb10181311cf33b20b300c6c40337c3ddcd133bc4")


@router.get("/proof/markdown-profile-check.json")
def markdown_profile_check():
    require_sdk("markdown", require_proof())
    return reviewed_report("markdown-profile-check.json", "a93e8381fe1a256790d8cf1498df2ecc1acfbafda38b0179451ca1fcfa2765f7")


@router.get("/proof/markdown-conformance.json")
def markdown_conformance():
    require_sdk("markdown", require_proof())
    return reviewed_report("markdown-conformance.json", "0ebfc8de4ae66ce2c1536c9a0087a2802162470faaac1b27278a3847684433cc")


@router.get("/proof/python-wrong-result-regression.json")
def wrong_result_regression():
    require_proof()
    return reviewed_report("python-wrong-result-regression.json", "8b7306cd7f1d8de7e22fc3e2d6bb0f950069fd4157b7168f4809029904d506c9")


@router.post("/proof/quickstarts/{sdk}/input", response_class=HTMLResponse)
async def personal_example(request: Request, sdk: SDK):
    evidence = require_proof()
    require_sdk(sdk, evidence)
    if request.headers.get("content-type", "").partition(";")[0] != "application/x-www-form-urlencoded":
        raise HTTPException(415, "Expected an example form", headers=HEADERS)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 4096:
            raise HTTPException(413, "Example too long", headers=HEADERS)
        data.extend(chunk)
    try:
        fields = parse_qs(data.decode("ascii"), keep_blank_values=True, max_num_fields=2, errors="strict", strict_parsing=True)
    except (UnicodeError, ValueError):
        raise HTTPException(422, "Invalid example form", headers=HEADERS) from None
    values, actions = fields.get("value", []), fields.get("action", [])
    if len(values) != 1 or actions not in (["run"], ["download"]):
        raise HTTPException(422, "Supply one input and action", headers=HEADERS)
    value = values[0].replace("\r\n", "\n")
    if not value.strip() or len(value) > 256 or "\0" in value:
        return replay_page(request, sdk, evidence, value=value[:256], input_error="Enter between 1 and 256 characters.")
    output, program = quickstart_inputs.run(sdk, value)
    if actions == ["download"]:
        return download(quickstart_inputs.export(offline_bytes(sdk), program), f"{sdk}-my-example.zip")
    return replay_page(request, sdk, evidence, value=value, personal_output=output)
