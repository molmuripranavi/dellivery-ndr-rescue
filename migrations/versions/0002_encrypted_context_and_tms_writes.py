"""encrypted context and tms writes

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tms_writes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("shipment_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'CONFIRMED', 'REJECTED', 'UNKNOWN')",
            name=op.f("ck_tms_writes_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_tms_writes_conversation_id_conversations"),
        ),
        sa.ForeignKeyConstraint(
            ["shipment_id"], ["shipments.id"], name=op.f("fk_tms_writes_shipment_id_shipments")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tms_writes")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_tms_writes_idempotency_key")),
    )
    op.create_index(
        op.f("ix_tms_writes_conversation_id"), "tms_writes", ["conversation_id"], unique=False
    )
    op.create_index(
        "uq_tms_writes_one_reattempt",
        "tms_writes",
        ["shipment_id"],
        unique=True,
        postgresql_where=sa.text("action = 'reattempt' AND status <> 'REJECTED'"),
    )
    op.add_column("conversations", sa.Column("language", sa.String(length=16), nullable=False))
    op.add_column("conversations", sa.Column("context", sa.Text(), nullable=False))
    op.add_column("conversations", sa.Column("tms_api_key", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "tms_api_key")
    op.drop_column("conversations", "context")
    op.drop_column("conversations", "language")
    op.drop_index(
        "uq_tms_writes_one_reattempt",
        table_name="tms_writes",
        postgresql_where=sa.text("action = 'reattempt' AND status <> 'REJECTED'"),
    )
    op.drop_index(op.f("ix_tms_writes_conversation_id"), table_name="tms_writes")
    op.drop_table("tms_writes")
