from fastapi import APIRouter

from app import board
from app.api.owner import DB, Owner

router = APIRouter()


@router.get("/api/board")
def get_board(identity: Owner, db: DB):
    return board.board(db, identity)
