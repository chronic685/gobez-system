"""Database engine and session setup.

SQLite by design: the System Design Plan calls for low ongoing cost, and this
prototype is meant to run on a single small server (or even a laptop) for one
pilot cohort. Swapping to Postgres later only means changing DATABASE_URL.
"""
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Anchored to this file's own directory, not the process's current working
# directory -- otherwise "uvicorn main:app" from backend/ and "python
# backend/seed_data.py" from the repo root would silently create two
# different database files.
DB_PATH = Path(__file__).resolve().parent / "gobez.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
