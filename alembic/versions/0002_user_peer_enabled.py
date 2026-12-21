"""users.peer_enabled: separate "peer should be on wg0" from "handshake recent"

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-15

Before this, users.is_active meant both things. A status read on a sleeping
phone (stale handshake) set it to False, so the peer was not restored onto
wg0 after a reboot even though the user never disconnected.
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("peer_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # Best available signal for existing rows: anyone who connected and was
    # never explicitly disconnected still has connection_at set
    # (disconnect_user clears it).
    op.execute("UPDATE users SET peer_enabled = TRUE WHERE connection_at IS NOT NULL")


def downgrade() -> None:
    op.drop_column("users", "peer_enabled")
