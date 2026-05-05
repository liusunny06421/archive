"""Add is_adult field to movies

Revision ID: a1b2c3d4e5f6
Revises: 9f2a3b5d1234
Create Date: 2025-01-02 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = '9f2a3b5d1234'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add is_adult column with default False
    op.add_column('movies', sa.Column('is_adult', sa.Boolean(), nullable=False, server_default='0'))


def downgrade() -> None:
    # Remove is_adult column
    op.drop_column('movies', 'is_adult')

