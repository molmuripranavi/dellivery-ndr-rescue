"""ndr feed, desk and audit

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("actor", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("awb", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    op.create_index(op.f("ix_audit_log_awb"), "audit_log", ["awb"], unique=False)
    op.create_table(
        "opt_outs",
        sa.Column("phone_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("phone_hash", name=op.f("pk_opt_outs")),
    )
    op.create_table(
        "stored_secrets",
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_stored_secrets")),
    )
    op.create_table(
        "ndr_events",
        sa.Column("ndr_id", sa.String(length=64), nullable=False),
        sa.Column("shipment_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("brand", sa.String(length=64), nullable=False),
        sa.Column("reason_code", sa.String(length=64), nullable=False),
        sa.Column("remark", sa.String(length=255), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=True),
        sa.Column("city", sa.String(length=64), nullable=True),
        sa.Column("attempt_no", sa.Integer(), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("phone_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["shipment_id"], ["shipments.id"], name=op.f("fk_ndr_events_shipment_id_shipments")
        ),
        sa.PrimaryKeyConstraint("ndr_id", name=op.f("pk_ndr_events")),
    )
    op.create_index(
        op.f("ix_ndr_events_attempted_at"), "ndr_events", ["attempted_at"], unique=False
    )
    op.create_index(op.f("ix_ndr_events_phone_hash"), "ndr_events", ["phone_hash"], unique=False)
    op.create_index(op.f("ix_ndr_events_shipment_id"), "ndr_events", ["shipment_id"], unique=False)
    op.add_column(
        "conversations",
        sa.Column("source", sa.String(length=8), nullable=False, server_default="eval"),
    )
    op.alter_column("conversations", "source", server_default=None)
    op.add_column("conversations", sa.Column("attention", sa.String(length=32), nullable=True))
    op.add_column("conversations", sa.Column("outcome", sa.String(length=16), nullable=True))
    op.add_column(
        "conversations", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "conversations", sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "conversations", sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("conversations", sa.Column("last_sender", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "last_sender")
    op.drop_column("conversations", "last_message_at")
    op.drop_column("conversations", "reminded_at")
    op.drop_column("conversations", "resolved_at")
    op.drop_column("conversations", "outcome")
    op.drop_column("conversations", "attention")
    op.drop_column("conversations", "source")
    op.drop_index(op.f("ix_ndr_events_shipment_id"), table_name="ndr_events")
    op.drop_index(op.f("ix_ndr_events_phone_hash"), table_name="ndr_events")
    op.drop_index(op.f("ix_ndr_events_attempted_at"), table_name="ndr_events")
    op.drop_table("ndr_events")
    op.drop_table("stored_secrets")
    op.drop_table("opt_outs")
    op.drop_index(op.f("ix_audit_log_awb"), table_name="audit_log")
    op.drop_table("audit_log")
