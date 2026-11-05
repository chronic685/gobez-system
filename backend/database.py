"""Database engine and session setup.

SQLite by default, so the prototype still runs with zero setup on a laptop.
Set the DATABASE_URL environment variable (e.g. to a Postgres URL, as a
real deployment -- see render.yaml -- provides) to use a real database
server instead; nothing else in the codebase needs to change.
"""
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Anchored to this file's own directory, not the process's current working
# directory -- otherwise "uvicorn main:app" from backend/ and "python
# backend/seed_data.py" from the repo root would silently create two
# different database files.
DB_PATH = Path(__file__).resolve().parent / "gobez.db"
DEFAULT_DATABASE_URL = f"sqlite:///{DB_PATH}"
DATABASE_URL = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)

# Render (and some other hosts) hand out URLs starting "postgres://", which
# SQLAlchemy's psycopg2 dialect no longer accepts -- it wants "postgresql://".
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# Pin the driver explicitly to psycopg2 (bundled in requirements.txt)
# instead of relying on SQLAlchemy's default dialect for a bare
# "postgresql://" URL, which has changed between SQLAlchemy versions.
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

# check_same_thread is a SQLite-only knob (lets FastAPI's threadpool share
# one connection across requests); passing it to Postgres would error.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
