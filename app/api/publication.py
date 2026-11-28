from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app import publication, publication_art
from app.api.owner import DB, OwnedRequest, Owner

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")


class PublicationConsent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preview_id: str = Field(pattern=r"^[A-Za-z0-9_-]{32}$")
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    approve_publication: Literal[True]

    @field_validator("approve_publication", mode="before")
    @classmethod
    def explicit_approval(cls, value):
        if value is not True:
            raise ValueError("Explicit publication approval is required")
        return value


@router.post("/api/requests/{request_id}/publication-preview")
def publication_preview(key: OwnedRequest, identity: Owner, db: DB):
    return publication.preview(db, key, identity)


@router.post("/api/publications")
def publish(body: PublicationConsent, identity: Owner, db: DB):
    return publication.approve(db, identity, body.preview_id, body.digest)


@router.delete("/api/publications/{slug}", status_code=204)
def revoke(slug: str, identity: Owner, db: DB):
    publication.revoke(db, identity, slug)
    return Response(status_code=204)


@router.get("/r/{slug}", response_class=HTMLResponse)
def replay(slug: str, request: Request, db: DB):
    return templates.TemplateResponse(request, "replay.html", {"page": "replay", "report": publication.replay(db, slug)},
                                      headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


def artwork(slug, db, card):
    projection = publication.replay(db, slug)
    return Response(publication_art.svg(projection, card), media_type="image/svg+xml",
                    headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                             "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'"})


@router.get("/r/{slug}/badge.svg")
def badge(slug: str, db: DB):
    return artwork(slug, db, False)


@router.get("/r/{slug}/card.svg")
def share_card(slug: str, db: DB):
    return artwork(slug, db, True)
