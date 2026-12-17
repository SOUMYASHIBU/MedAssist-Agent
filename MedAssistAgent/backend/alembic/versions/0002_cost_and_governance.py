"""cost analysis (llm_usage_records) + tamper-evident audit chain columns

Revision ID: 0002
Revises: 0001

Idempotent on purpose: databases that were first created with AUTO_CREATE_TABLES (Base.metadata.create_all)
may already contain an older `llm_usage_records` table or lack the audit chain columns.
"""
from alembic import op
import sqlalchemy as sa


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _columns(inspector, table: str) -> set[str]:
    return {c["name"] for c in inspector.get_columns(table)}


def _indexes(inspector, table: str) -> set[str]:
    return {i["name"] for i in inspector.get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    # ---- LLM usage / cost ------------------------------------------------------------------------------
    if "llm_usage_records" not in tables:
        op.create_table(
            "llm_usage_records",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("case_id", sa.Uuid(), nullable=True),
            sa.Column("agent_name", sa.String(length=64), nullable=False),
            sa.Column("provider", sa.String(length=64), nullable=False),
            sa.Column("model", sa.String(length=150), nullable=False),
            sa.Column("input_tokens", sa.Integer(), nullable=True),
            sa.Column("output_tokens", sa.Integer(), nullable=True),
            sa.Column("total_tokens", sa.Integer(), nullable=True),
            sa.Column("estimated_cost", sa.Float(), nullable=True),
            sa.Column("currency", sa.String(length=8), nullable=False),
            sa.Column("latency_ms", sa.Float(), nullable=True),
            sa.Column("usage_available", sa.Boolean(), nullable=False),
            sa.Column("request_id", sa.String(length=128), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="success"),
            sa.Column("error_type", sa.String(length=64), nullable=True),
            sa.ForeignKeyConstraint(["case_id"], ["clinical_cases.case_id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_llm_usage_records_case_id", "llm_usage_records", ["case_id"])
        op.create_index("ix_llm_usage_records_created_at", "llm_usage_records", ["created_at"])
    else:  # older shape created by create_all
        cols = _columns(insp, "llm_usage_records")
        if "status" not in cols:
            op.add_column("llm_usage_records", sa.Column("status", sa.String(length=16), nullable=False, server_default="success"))
        if "error_type" not in cols:
            op.add_column("llm_usage_records", sa.Column("error_type", sa.String(length=64), nullable=True))
        if "ix_llm_usage_records_created_at" not in _indexes(insp, "llm_usage_records"):
            op.create_index("ix_llm_usage_records_created_at", "llm_usage_records", ["created_at"])

    # ---- Audit hash chain ------------------------------------------------------------------------------
    cols = _columns(insp, "audit_logs")
    if "seq" not in cols:
        op.add_column("audit_logs", sa.Column("seq", sa.BigInteger(), nullable=True))
    if "prev_hash" not in cols:
        op.add_column("audit_logs", sa.Column("prev_hash", sa.String(length=64), nullable=True))
    if "entry_hash" not in cols:
        op.add_column("audit_logs", sa.Column("entry_hash", sa.String(length=64), nullable=True))
    if "ux_audit_logs_seq" not in _indexes(insp, "audit_logs"):
        op.create_index("ux_audit_logs_seq", "audit_logs", ["seq"], unique=True)  # NULLs (legacy rows) are allowed to repeat


def downgrade() -> None:
    op.drop_index("ux_audit_logs_seq", table_name="audit_logs")
    op.drop_column("audit_logs", "entry_hash")
    op.drop_column("audit_logs", "prev_hash")
    op.drop_column("audit_logs", "seq")
    op.drop_index("ix_llm_usage_records_created_at", table_name="llm_usage_records")
    op.drop_index("ix_llm_usage_records_case_id", table_name="llm_usage_records")
    op.drop_table("llm_usage_records")
