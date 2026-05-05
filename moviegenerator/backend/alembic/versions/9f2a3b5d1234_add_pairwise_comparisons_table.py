"""Add pairwise_comparisons table

Revision ID: 9f2a3b5d1234
Revises: 8c85d4f88a30
Create Date: 2026-01-02 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '9f2a3b5d1234'
down_revision = '8c85d4f88a30'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create pairwise_comparisons table
    op.create_table(
        'pairwise_comparisons',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('movie_a_id', sa.Integer(), nullable=False),
        sa.Column('movie_b_id', sa.Integer(), nullable=False),
        sa.Column('chosen_movie_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.ForeignKeyConstraint(['chosen_movie_id'], ['movies.id'], ),
        sa.ForeignKeyConstraint(['movie_a_id'], ['movies.id'], ),
        sa.ForeignKeyConstraint(['movie_b_id'], ['movies.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create indexes
    op.create_index('idx_user_movies', 'pairwise_comparisons', ['user_id', 'movie_a_id', 'movie_b_id'])
    op.create_index('idx_user_created', 'pairwise_comparisons', ['user_id', 'created_at'])
    op.create_index(op.f('ix_pairwise_comparisons_id'), 'pairwise_comparisons', ['id'], unique=False)
    op.create_index(op.f('ix_pairwise_comparisons_user_id'), 'pairwise_comparisons', ['user_id'], unique=False)


def downgrade() -> None:
    # Drop indexes
    op.drop_index(op.f('ix_pairwise_comparisons_user_id'), table_name='pairwise_comparisons')
    op.drop_index(op.f('ix_pairwise_comparisons_id'), table_name='pairwise_comparisons')
    op.drop_index('idx_user_created', table_name='pairwise_comparisons')
    op.drop_index('idx_user_movies', table_name='pairwise_comparisons')
    
    # Drop table
    op.drop_table('pairwise_comparisons')

