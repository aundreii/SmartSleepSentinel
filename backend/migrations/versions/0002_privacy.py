"""Add versioned privacy consent and data-rights requests."""

from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'privacy_consents',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), primary_key=True),
        sa.Column('notice_version', sa.String(32), primary_key=True),
        sa.Column('accepted_at', sa.DateTime(), nullable=False),
        sa.Column('notice_snapshot', sa.JSON(), nullable=False),
    )
    op.create_table(
        'privacy_requests',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('details', sa.String(2000), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime()),
        sa.Column('updated_by', sa.Integer(), sa.ForeignKey('users.id')),
    )
    op.create_index('ix_privacy_requests_user_id', 'privacy_requests', ['user_id'])


def downgrade():
    op.drop_index('ix_privacy_requests_user_id', table_name='privacy_requests')
    op.drop_table('privacy_requests')
    op.drop_table('privacy_consents')
