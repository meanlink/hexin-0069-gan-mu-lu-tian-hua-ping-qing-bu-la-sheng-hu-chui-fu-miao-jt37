import pytest

from domain import rulers
from domain.calibration import calibrate


class FakeDB:
    """The few SQL statements ``domain.rulers`` issues, against a dict store."""

    def __init__(self, card_means, sessions):
        self.card_means = card_means
        self.sessions = sessions
        self.rulers = {}
        self.loans = {}
        self.next_id = 1
        self.fail_insert = False

    def execute(self, query, params=()):
        text = " ".join(query.split())
        if text.startswith("SELECT fabric_g, avg"):
            return Result(self.card_means)
        if text.startswith("SELECT * FROM sag_examples"):
            return Result([{"ref": f"SIM-{n:03}"} for n in range(1, 232)])
        if text.startswith("SELECT * FROM traced_datums"):
            return Result(None)
        if text.startswith("SELECT * FROM forecast_sessions"):
            session_id = params[0]
            return Result(self.sessions.get(session_id))
        if text.startswith("SELECT ruler_id FROM ruler_loans"):
            session_id = params[0]
            ruler_id = self.loans.get(session_id)
            return Result({"ruler_id": ruler_id} if ruler_id else None)
        if text.startswith("INSERT INTO ruler_loans"):
            self.loans[params[0]] = params[1]
            return Result({})
        if text.startswith("SELECT id FROM tracing_rulers WHERE source_digest"):
            for rid, ruler in self.rulers.items():
                if ruler["source_digest"] == params[0]:
                    return Result({"id": rid})
            return Result(None)
        if text.startswith("INSERT INTO tracing_rulers"):
            if self.fail_insert:
                raise RuntimeError("interrupted before insert")
            rid = self.next_id
            self.next_id += 1
            self.rulers[rid] = {
                "id": rid, "marks": params[0].obj, "card_count": params[1],
                "source_digest": params[2], "issued_by": params[3],
            }
            return Result({"id": rid})
        if text.startswith("SELECT * FROM tracing_rulers WHERE id"):
            return Result(self.rulers[params[0]])
        if text.startswith("SELECT l.ruler_id,r.marks"):
            session_id = params[0]
            rid = self.loans.get(session_id)
            if rid is None:
                return Result(None)
            ruler = self.rulers[rid]
            return Result({
                "session_id": session_id, "ruler_id": rid, "marks": ruler["marks"],
                "card_count": ruler["card_count"], "issued_at": None,
            })
        raise AssertionError(text)


class Result:
    def __init__(self, rows):
        if rows is None or isinstance(rows, dict):
            self.rows = rows
        else:
            self.rows = list(rows)

    def fetchone(self):
        if self.rows is None:
            return None
        if isinstance(self.rows, dict):
            return self.rows
        return self.rows[0]

    def fetchall(self):
        return self.rows if isinstance(self.rows, list) else []


MEANS = [
    {"fabric_g": 76, "mean_mm": 12.1501, "card_count": 160},
    {"fabric_g": 89, "mean_mm": 14.3524, "card_count": 160},
    {"fabric_g": 102, "mean_mm": 16.3599, "card_count": 160},
    {"fabric_g": 115, "mean_mm": 18.4504, "card_count": 160},
]


def _session(session_id=1):
    return {"session_id": session_id, "span_code": "SPAN-C11", "opened_by": "operator"}


def test_cut_ruler_returns_number_and_marks():
    db = FakeDB(MEANS, {})
    view = rulers.issue_ruler(db, "operator")
    assert view["ruler_no"] == "TR-0001"
    assert set(view["marks"]) == {"76", "89", "102", "115"}
    assert len(set(view["marks"].values())) <= 2
    assert view["card_count"] >= 24


def test_borrow_is_idempotent_on_retry():
    db = FakeDB(MEANS, {1: _session()})
    first = rulers.borrow(db, 1, "operator")
    second = rulers.borrow(db, 1, "operator")
    assert first["ruler_no"] == second["ruler_no"]
    assert second["reused"] is True
    assert len(db.rulers) == 1
    assert len(db.loans) == 1


def test_failed_issue_leaves_no_ruler_number():
    db = FakeDB(MEANS, {1: _session()})
    db.fail_insert = True
    with pytest.raises(RuntimeError):
        rulers.borrow(db, 1, "operator")
    assert db.rulers == {}
    assert db.loans == {}
    db.fail_insert = False
    retry = rulers.borrow(db, 1, "operator")
    assert retry["ruler_no"] == "TR-0001"


def test_existing_loan_keeps_old_marks_after_new_cut():
    db = FakeDB(MEANS, {1: _session(1), 2: _session(2)})
    old = rulers.borrow(db, 1, "operator")
    # A later book revision cuts a fresh ruler for a new session.
    db.card_means = [dict(row, mean_mm=row["mean_mm"] + 3) for row in MEANS]
    new = rulers.borrow(db, 2, "operator")
    assert new["ruler_no"] != old["ruler_no"]
    kept = rulers.lookup(db, 1)
    assert kept["ruler_no"] == old["ruler_no"]
    assert kept["marks"] == old["marks"]


def test_uncoverable_book_refuses_to_issue():
    spread = [
        {"fabric_g": 50, "mean_mm": 10, "card_count": 160},
        {"fabric_g": 60, "mean_mm": 16, "card_count": 160},
        {"fabric_g": 70, "mean_mm": 22, "card_count": 160},
    ]
    assert calibrate([(row["fabric_g"], row["mean_mm"]) for row in spread]) is None
