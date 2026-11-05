"""Alembic environment: wires migrations to the app's own models and database.

The database URL comes from the same place the app gets it (database.py: the
DATABASE_URL environment variable, SQLite file by default), so `alembic
upgrade head` always migrates the database the app will actually use. A URL
set explicitly on the Alembic config (cfg.set_main_option("sqlalchemy.url",
...)) wins -- the migration tests use that to migrate a throwaway file.
"""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

import database
import models  # noqa: F401  (importing registers every table on Base.metadata)

config = context.config

if config.config_file_name is not None:
    # Don't silence the app's own loggers when Alembic runs inside another process (e.g. pytest).
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = database.Base.metadata


def _url() -> str:
    return config.get_main_option("sqlalchemy.url") or database.DATABASE_URL


def _is_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


def run_migrations_offline() -> None:
    """Emit the migration as SQL text instead of running it (`alembic upgrade head --sql`)."""
    url = _url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=_is_sqlite(url),
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = _url()
    connect_args = {"check_same_thread": False} if _is_sqlite(url) else {}
    connectable = create_engine(url, poolclass=pool.NullPool, connect_args=connect_args)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            # SQLite can't ALTER most things in place; batch mode rebuilds the table instead.
            render_as_batch=_is_sqlite(url),
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
