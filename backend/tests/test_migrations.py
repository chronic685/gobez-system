"""The Alembic migrations are the only thing that creates the schema now, so
these tests guard them: they must build exactly what models.py describes,
work from an empty database, downgrade cleanly, and -- because SQLite lets
you create tables in any order but Postgres does not -- emit Postgres DDL in
an order where every table is created after the tables it references."""
import io
import re
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

import database
import models  # noqa: F401  (registers every table on Base.metadata)

BACKEND = Path(__file__).resolve().parent.parent
EXPECTED_TABLES = {
    "schools", "courses", "users", "cohorts", "certificates", "modules",
    "assignments", "chapters", "quizzes", "questions", "submissions",
}


def _config(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)  # a throwaway DB, never the real one
    return cfg


@pytest.fixture()
def sqlite_url(tmp_path):
    return f"sqlite:///{(tmp_path / 'migrated.db').as_posix()}"


def test_upgrade_from_empty_database_creates_every_table(sqlite_url):
    command.upgrade(_config(sqlite_url), "head")
    tables = set(inspect(create_engine(sqlite_url)).get_table_names())
    assert EXPECTED_TABLES <= tables
    assert tables - EXPECTED_TABLES == {"alembic_version"}


def test_migrated_schema_matches_models_exactly(sqlite_url):
    """Fails if someone edits models.py without writing a migration (or the reverse)."""
    command.upgrade(_config(sqlite_url), "head")
    with create_engine(sqlite_url).connect() as conn:
        diffs = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}),
                                 database.Base.metadata)
    assert diffs == [], f"models.py and the migrations disagree: {diffs}"


def test_downgrade_to_base_removes_everything(sqlite_url):
    cfg = _config(sqlite_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    assert set(inspect(create_engine(sqlite_url)).get_table_names()) <= {"alembic_version"}


def test_upgrade_is_repeatable(sqlite_url):
    cfg = _config(sqlite_url)
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # already at head: a no-op, not an error


def test_postgres_ddl_creates_tables_after_the_tables_they_reference():
    out = io.StringIO()
    cfg = _config("postgresql+psycopg2://user:pw@localhost/gobez")  # offline: no connection is made
    cfg.output_buffer = out
    command.upgrade(cfg, "head", sql=True)
    sql = out.getvalue()

    created = set()
    for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\)", sql, re.S):
        table, body = m.group(1), m.group(2)
        for ref in set(re.findall(r"REFERENCES (\w+)", body)) - {table}:
            assert ref in created, f"{table} references {ref}, which doesn't exist yet on Postgres"
        created.add(table)
    assert created - {"alembic_version"} == EXPECTED_TABLES  # Alembic's own bookkeeping table is also created
    # the users <-> cohorts cycle is closed by a separate ALTER, after both exist
    assert sql.index("CREATE TABLE cohorts") < sql.index("fk_users_cohort_id_cohorts")
