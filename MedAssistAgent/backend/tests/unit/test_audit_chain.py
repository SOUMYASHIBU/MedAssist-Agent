from sqlalchemy import delete, update

from app.database.models import AuditLog
from app.database.repositories.audit_repo import AuditRepository
from app.governance.audit_chain import verify_chain


def _fill(session, n=5, chain=True):
    repo = AuditRepository(session, chain=chain)
    for i in range(n):
        repo.add_audit(f"evt{i}", "tester", {"i": i, "x": 1.5}, None, f"req{i}")


def test_chain_verifies(session):
    _fill(session)
    r = verify_chain(session)
    assert r.valid and r.checked == 5 and r.head_seq == 5 and r.head_hash


def test_modified_row_detected(session):
    _fill(session)
    session.execute(update(AuditLog).where(AuditLog.seq == 3).values(actor="someone-else"))
    session.commit()
    r = verify_chain(session)
    assert not r.valid and r.first_error["seq"] == 3 and "modified" in r.first_error["reason"]


def test_deleted_middle_row_detected(session):
    _fill(session)
    session.execute(delete(AuditLog).where(AuditLog.seq == 2))
    session.commit()
    r = verify_chain(session)
    assert not r.valid and "gap" in r.first_error["reason"]


def test_legacy_unchained_rows_reported_not_failed(session):
    _fill(session, 2, chain=False)
    _fill(session, 2, chain=True)
    r = verify_chain(session)
    assert r.valid and r.unchained_rows == 2 and r.checked == 2
