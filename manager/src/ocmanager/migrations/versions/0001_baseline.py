"""Baseline: the schema as of manager 0.2 (all tables created by create_all).

Installations from before migrations existed are stamped with this revision on
their first start; nothing is changed.

Revision ID: 0001_baseline
Revises:
"""

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
