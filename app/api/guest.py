import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from app import guest_trial
from app.api.owner import COOKIE, DB, trusted_origin
from app.auth import SESSION_SECONDS

router = APIRouter()


@router.post("/try", dependencies=[Depends(trusted_origin)])
def start_trial(request: Request, db: DB):
    if not guest_trial.enabled():
        raise HTTPException(404, "Not found")
    peer = request.client.host if request.client else "local"
    db.limit("trial:all", 200, 3600)
    db.limit("trial:" + peer, 6, 3600)
    identity = guest_trial.PREFIX + secrets.token_hex(8)
    token = db.login(db.create_owner(identity), peer)
    response = RedirectResponse("/app/requests/new", status_code=303)
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, secure=True, httponly=True, samesite="strict")
    return response
