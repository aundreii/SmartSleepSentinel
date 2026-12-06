"""Initial accounts, sessions, sleep logs and report snapshots."""
from alembic import op
import sqlalchemy as sa

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('users', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('name', sa.String(100), nullable=False), sa.Column('email', sa.String(254), nullable=False, unique=True), sa.Column('password', sa.String(255), nullable=False), sa.Column('role', sa.String(20), nullable=False))
    op.create_table('sessions', sa.Column('token', sa.String(64), primary_key=True), sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False), sa.Column('expires', sa.DateTime(), nullable=False))
    op.create_table('sleep_logs', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False), sa.Column('date', sa.Date(), nullable=False), sa.Column('bedtime', sa.String(5), nullable=False), sa.Column('wake_time', sa.String(5), nullable=False), *[sa.Column(name, sa.Integer(), nullable=False) for name in ['latency', 'awakenings', 'quality', 'sleepiness', 'naps', 'caffeine']], sa.Column('notes', sa.String(2000), nullable=False), sa.Column('duration', sa.Float(), nullable=False), sa.UniqueConstraint('user_id', 'date', name='uq_user_sleep_date'))
    op.create_index('ix_sleep_logs_user_id', 'sleep_logs', ['user_id'])
    op.create_table('reports', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False), sa.Column('submitted', sa.DateTime(), nullable=False), sa.Column('period', sa.Integer(), nullable=False), sa.Column('status', sa.String(20), nullable=False), sa.Column('snapshot', sa.JSON(), nullable=False))

def downgrade():
    op.drop_table('reports')
    op.drop_index('ix_sleep_logs_user_id', table_name='sleep_logs')
    op.drop_table('sleep_logs')
    op.drop_table('sessions')
    op.drop_table('users')
