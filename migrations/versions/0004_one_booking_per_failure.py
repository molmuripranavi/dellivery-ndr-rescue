"""One booking per failed delivery instead of per shipment.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

INDEX = "uq_tms_writes_one_reattempt"
LIVE = sa.text("action = 'reattempt' AND status <> 'REJECTED'")


def upgrade() -> None:
    for table in ("conversations", "tms_writes"):
        op.add_column(table, sa.Column("ndr_id", sa.String(64), nullable=False, server_default=""))
        op.execute(
            f"UPDATE {table} t SET ndr_id = e.ndr_id FROM ("  # noqa: S608
            " SELECT DISTINCT ON (shipment_id) shipment_id, ndr_id FROM ndr_events"
            " ORDER BY shipment_id, attempted_at DESC) e WHERE e.shipment_id = t.shipment_id"
        )
        op.alter_column(table, "ndr_id", server_default=None)
    op.create_index(op.f("ix_conversations_ndr_id"), "conversations", ["ndr_id"])
    op.drop_index(INDEX, table_name="tms_writes")
    op.create_index(
        INDEX, "tms_writes", ["shipment_id", "ndr_id"], unique=True, postgresql_where=LIVE
    )


def downgrade() -> None:
    op.drop_index(INDEX, table_name="tms_writes")
    op.create_index(INDEX, "tms_writes", ["shipment_id"], unique=True, postgresql_where=LIVE)
    op.drop_index(op.f("ix_conversations_ndr_id"), table_name="conversations")
    op.drop_column("tms_writes", "ndr_id")
    op.drop_column("conversations", "ndr_id")
