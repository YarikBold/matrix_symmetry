"""Среда миграций для учебной базы SQLite."""

from alembic import context

from storage.models import Base, make_engine

config = context.config
engine = make_engine(config.attributes.get("database_url"))

if context.is_offline_mode():
    context.configure(
        url=engine.url, target_metadata=Base.metadata,
        literal_binds=True, render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata,
                          render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
engine.dispose()
