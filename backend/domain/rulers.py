"""Tracing rulers, forecast sessions, and the two-mark calibration workflow.

A ruler is cut once from the measured card book.  Every tier is drawn with one
of the two graduations, so a ruler is only issued when
:func:`domain.calibration.calibrate` can place all tiers within tolerance.
Issuing is idempotent per session: an interruption either leaves no ruler, in
which case a later request issues one, or leaves the complete ruler, in which
case later requests reuse it.  Loads handed out earlier keep their ruler.
"""
from hashlib import sha256
import json

from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain.calibration import TOLERANCE_MM, calibrate
from domain.screens import span
from domain.training import card_means, history


def _digest(rows) -> str:
    return sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()


def _means(conn):
    rows = card_means(conn)
    if not rows:
        raise DomainError(409, "The measured card book is empty")
    return [(row["fabric_g"], row["mean_mm"]) for row in rows]


def _issue(conn, actor):
    """Create one ruler for the whole book, or fail without leaving a ruler."""
    rows = history(conn)
    if len(rows) < 24:
        raise DomainError(409, "At least 24 measured cards are needed to cut a ruler")
    tiers = _means(conn)
    assignment = calibrate(tiers)
    if assignment is None:
        raise DomainError(409, "Two graduations cannot cover every fabric tier")
    marks = {str(weight): str(mark) for weight, mark in sorted(assignment.items())}
    digest = _digest({"tiers": [(weight, str(mean)) for weight, mean in tiers],
                      "marks": marks})
    ruler = conn.execute(
        "SELECT id FROM tracing_rulers WHERE source_digest=%s", (digest,),
    ).fetchone()
    if ruler is not None:
        return ruler["id"], False
    return conn.execute(
        """INSERT INTO tracing_rulers (marks,card_count,source_digest,issued_by)
           VALUES (%s,%s,%s,%s) RETURNING id""",
        (Jsonb(marks), len(rows), digest, actor),
    ).fetchone()["id"], False


def _view(conn, ruler_id, session_id, reuse):
    ruler = conn.execute("SELECT * FROM tracing_rulers WHERE id=%s", (ruler_id,)).fetchone()
    return {
        "session_id": session_id,
        "ruler_no": f"TR-{ruler['id']:04d}",
        "marks": ruler["marks"],
        "card_count": ruler["card_count"],
        "tolerance_mm": str(TOLERANCE_MM),
        "reused": reuse,
    }


def issue_ruler(conn, actor):
    """Cut a new ruler from the book for a fresh session."""
    return _view(conn, _issue(conn, actor)[0], None, False)


def open_session(conn, code, actor):
    span(conn, code)
    return conn.execute(
        "INSERT INTO forecast_sessions (span_code,opened_by) VALUES (%s,%s) RETURNING *",
        (code, actor),
    ).fetchone()


def borrow(conn, session_id, actor):
    """Hand a session its ruler; repeat calls return the same ruler."""
    session = conn.execute(
        "SELECT * FROM forecast_sessions WHERE id=%s FOR UPDATE", (session_id,),
    ).fetchone()
    if session is None:
        raise DomainError(404, "Forecast session not found")
    loan = conn.execute(
        "SELECT ruler_id FROM ruler_loans WHERE session_id=%s", (session_id,),
    ).fetchone()
    if loan is not None:
        return _view(conn, loan["ruler_id"], session_id, True)
    ruler_id, _ = _issue(conn, actor)
    conn.execute(
        "INSERT INTO ruler_loans (session_id,ruler_id) VALUES (%s,%s)", (session_id, ruler_id),
    )
    return _view(conn, ruler_id, session_id, False)


def lookup(conn, session_id):
    """The ruler a session was handed, with its graduations keyed by tier."""
    loan = conn.execute(
        """SELECT l.ruler_id,r.marks,r.card_count,r.issued_at,l.session_id
           FROM ruler_loans l JOIN tracing_rulers r ON r.id=l.ruler_id
           WHERE l.session_id=%s""", (session_id,),
    ).fetchone()
    if loan is None:
        raise DomainError(404, "Session has not borrowed a ruler")
    return _record(loan)


def latest_for_span(conn, code):
    """The ruler carried by the span's most recent forecast session."""
    loan = conn.execute(
        """SELECT l.ruler_id,r.marks,r.card_count,r.issued_at,l.session_id
           FROM forecast_sessions s
           JOIN ruler_loans l ON l.session_id=s.id
           JOIN tracing_rulers r ON r.id=l.ruler_id
           WHERE s.span_code=%s ORDER BY s.id DESC LIMIT 1""", (code,),
    ).fetchone()
    if loan is None:
        raise DomainError(404, "Span has no forecast session with a ruler")
    return _record(loan)


def _record(loan):
    return {
        "session_id": loan["session_id"],
        "ruler_no": f"TR-{loan['ruler_id']:04d}",
        "marks": loan["marks"],
        "card_count": loan["card_count"],
        "issued_at": loan["issued_at"],
    }
