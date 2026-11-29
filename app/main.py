from contextlib import asynccontextmanager
from pathlib import Path

from anyio import create_task_group
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import guest_trial, watch_delivery, workspace
from app.api import board, guest, proof, publication, run_control, url_watch, watch
from app.api.owner import router
from app.docs_ingestion.fetch import ReviewError
from app.docs_ingestion.review import MissingReview, SEEDS, StaleReview
from app.handoff.studio import StudioConflict
from app.orchestrator.rookies import ReservationConflict
from app.verifier.experiment import ExperimentConflict
from app.auth import OwnerStore, TooManyRequests, database_path


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.owners = OwnerStore(database_path())
    destination = watch_delivery.Destination.configured()
    if destination is None:
        yield
    else:
        async with create_task_group() as tasks:
            tasks.start_soon(watch_delivery.serve, application.state.owners, destination)
            try:
                yield
            finally:
                tasks.cancel_scope.cancel()


ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Day One", lifespan=lifespan)
app.include_router(router)
app.include_router(workspace.router)
app.include_router(publication.router)
app.include_router(watch.router)
app.include_router(url_watch.router)
app.include_router(board.router)
app.include_router(proof.router)
app.include_router(run_control.router)
app.include_router(guest.router)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "templates")

@app.middleware("http")
async def private_cache(request: Request, call_next):
    response = await call_next(request)
    if request.url.path == "/app" or request.url.path.startswith(("/api/", "/app/")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(ReviewError)
async def invalid_review(request: Request, error: ReviewError):
    return JSONResponse({"detail": str(error)}, status_code=422)


@app.exception_handler(MissingReview)
async def missing_review(request: Request, error: MissingReview):
    return JSONResponse({"detail": "Review or approval unavailable"}, status_code=404)


@app.exception_handler(StaleReview)
async def stale_review(request: Request, error: StaleReview):
    return JSONResponse({"detail": "Revision conflict; inspect the current preflight"}, status_code=409)


@app.exception_handler(ExperimentConflict)
@app.exception_handler(StudioConflict)
@app.exception_handler(ReservationConflict)
async def execution_conflict(request: Request, error: StudioConflict | ExperimentConflict | ReservationConflict):
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.exception_handler(TooManyRequests)
async def rate_limited(request: Request, error: TooManyRequests):
    return JSONResponse({"detail": "Too many requests"}, status_code=429, headers={"Retry-After": "60"})


TARGETS = [
    ("apify", "Apify", "Automation", "AP"),
    ("box", "Box", "Content management", "BX"),
    ("fly", "Fly.io", "Compute", "FL"),
    ("ollama", "Ollama", "Model runtime", "OL"),
    ("pinecone", "Pinecone", "Vector database", "PC"),
    ("typesafe", "TypeSafe AI", "AI development", "TS"),
]


@app.get("/", response_class=HTMLResponse)
def observatory(request: Request):
    evidence = proof.reviewed()
    statuses = evidence["partners"] if evidence else {}
    trial = guest_trial.enabled()
    headers = dict(proof.HEADERS) if evidence else {}
    if trial:
        # A no-referrer page sends "Origin: null" with its form POST, which the trusted-origin check rejects.
        headers["Referrer-Policy"] = "same-origin"
    return templates.TemplateResponse(request, "lab.html", {"page": "lab", "targets": TARGETS, "seeds": SEEDS, "statuses": statuses,
                                                          "evidence": evidence, "trial": trial, "hero": evidence.get("hero") if evidence else None},
                                      headers=headers or None)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
