"""Persist successful email verification for regular accounts."""

from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'verified_emails',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), primary_key=True),
        sa.Column('email', sa.String(254), nullable=False),
        sa.Column('verified_at', sa.DateTime(), nullable=False),
    )


def downgrade():
    op.drop_table('verified_emails')
