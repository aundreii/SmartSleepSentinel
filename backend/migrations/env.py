import os
from alembic import context
from sqlalchemy import create_engine, pool

os.environ['AUTO_CREATE_TABLES'] = 'false'
from app.main import Base, DATABASE_URL

if context.is_offline_mode():
    context.configure(url=DATABASE_URL, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction(): context.run_migrations()
else:
    engine = create_engine(DATABASE_URL, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
        with context.begin_transaction(): context.run_migrations()
