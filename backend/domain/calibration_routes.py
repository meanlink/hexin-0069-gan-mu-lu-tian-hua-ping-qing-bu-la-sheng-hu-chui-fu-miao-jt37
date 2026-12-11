from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from core.access import allow
from core.db import transaction
from domain import rulers

router = APIRouter(tags=["Tracing ruler calibration"])


class SessionForm(BaseModel):
    span_code: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,23}$")


@router.post("/calibration/rulers", status_code=201)
def cut_ruler(user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return rulers.issue_ruler(conn, user["username"])


@router.post("/calibration/sessions", status_code=201)
def open_session(form: SessionForm, user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return rulers.open_session(conn, form.span_code, user["username"])


@router.post("/calibration/sessions/{session_id}/borrow", status_code=201)
def borrow_ruler(session_id: int, user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return rulers.borrow(conn, session_id, user["username"])


@router.get("/calibration/sessions/{session_id}/ruler")
def ruler_for_session(session_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return rulers.lookup(conn, session_id)


@router.get("/spans/{code}/forecast/ruler")
def ruler_for_span(code: str, _user=Depends(allow())):
    with transaction() as conn:
        return rulers.latest_for_span(conn, code)
