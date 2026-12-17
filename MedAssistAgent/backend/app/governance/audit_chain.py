"""Tamper-evident audit log: every audit row stores `entry_hash = SHA-256(prev_hash | seq | fields)`.

What this DETECTS: edited rows, deleted rows in the middle of the log (sequence gap), reordered rows.
What it does NOT detect on its own: deletion of the most recent rows, or a full re-computation of the
chain by someone with database write access. Mitigate by periodically exporting `head_hash` (see
`GET /governance/audit-chain/verify`) to storage the database administrator cannot write to.
Rows written before the chain existed have NULL seq/hash and are reported as `unchained_rows`.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import AuditLog

GENESIS_HASH = "0" * 64


def normalize_ts(ts: datetime) -> str:
    """Canonical UTC string. SQLite returns naive datetimes (stored as UTC); PostgreSQL returns aware ones."""
    if ts.tzinfo is not None:
        ts = ts.astimezone(timezone.utc).replace(tzinfo=None)
    return ts.strftime("%Y-%m-%dT%H:%M:%S.%f")


def compute_entry_hash(prev_hash: str, seq: int, case_id: Any, event_type: str, actor: str, details: Any,
                       request_id: Optional[str], created_at: datetime) -> str:
    canonical = json.dumps(
        [prev_hash, seq, str(case_id) if case_id else "", event_type, actor, details, request_id or "", normalize_ts(created_at)],
        sort_keys=True, separators=(",", ":"), default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class ChainReport:
    valid: bool
    checked: int
    unchained_rows: int
    head_seq: Optional[int]
    head_hash: Optional[str]
    first_error: Optional[dict[str, Any]] = None


def verify_chain(session: Session) -> ChainReport:
    unchained = session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.seq.is_(None))) or 0
    rows = session.scalars(select(AuditLog).where(AuditLog.seq.is_not(None)).order_by(AuditLog.seq)).yield_per(500)
    prev_hash, expected_seq, checked = GENESIS_HASH, None, 0
    head_seq: Optional[int] = None
    head_hash: Optional[str] = None
    for row in rows:
        problem: Optional[str] = None
        if expected_seq is not None and row.seq != expected_seq:
            problem = f"sequence gap: expected {expected_seq}, found {row.seq} (rows missing)"
        elif row.prev_hash != prev_hash:
            problem = "prev_hash does not match the preceding entry"
        else:
            recomputed = compute_entry_hash(row.prev_hash, row.seq, row.case_id, row.event_type, row.actor, row.details, row.request_id, row.created_at)
            if recomputed != row.entry_hash:
                problem = "entry_hash mismatch (row content was modified)"
        if problem:
            return ChainReport(False, checked, unchained, head_seq, head_hash, {"seq": row.seq, "id": str(row.id), "reason": problem})
        prev_hash, expected_seq = row.entry_hash, row.seq + 1
        head_seq, head_hash = row.seq, row.entry_hash
        checked += 1
    return ChainReport(True, checked, unchained, head_seq, head_hash)
