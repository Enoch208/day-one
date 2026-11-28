from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Day One")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "templates")

TARGETS = [
    ("Apify", "Automation", "AP"),
    ("Box", "Content management", "BX"),
    ("Fly.io", "Compute", "FL"),
    ("Ollama", "Model runtime", "OL"),
    ("Pinecone", "Vector database", "PC"),
    ("TypeSafe AI", "AI development", "TS"),
]


@app.get("/", response_class=HTMLResponse)
def observatory(request: Request):
    return templates.TemplateResponse(request, "lab.html", {"page": "lab", "targets": TARGETS})


@app.get("/app", response_class=HTMLResponse)
def workspace(request: Request):
    return templates.TemplateResponse(request, "workspace.html", {"page": "workspace"})


@app.get("/app/requests/new", response_class=HTMLResponse)
def new_request(request: Request):
    return templates.TemplateResponse(request, "request.html", {"page": "request"})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
