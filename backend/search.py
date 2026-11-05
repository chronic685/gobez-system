"""Shared query logic for GET /admin/search and GET /school-admin/search.

Case-insensitive partial match (LIKE '%q%') on user name/email and course
title. The search term is escaped so a literal % or _ typed by the user
matches itself instead of acting as a wildcard. Each list is capped so a
one-letter query on a big deployment can't return the whole table.
"""
from sqlalchemy import or_
from sqlalchemy.orm import Session

import models

RESULT_LIMIT = 25


def _contains(column, term: str):
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.ilike(f"%{escaped}%", escape="\\")


def search_users(db: Session, term: str, school_id: int | None = None) -> list[dict]:
    """school_id=None searches every user (platform admin); otherwise only
    users whose school_id matches -- the filter is part of the query itself,
    not applied to results afterwards."""
    q = db.query(models.User).filter(
        or_(_contains(models.User.name, term), _contains(models.User.email, term))
    )
    if school_id is not None:
        q = q.filter(models.User.school_id == school_id)
    return [
        {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
         "school_id": u.school_id, "cohort_id": u.cohort_id}
        for u in q.order_by(models.User.name).limit(RESULT_LIMIT).all()
    ]


def search_courses(db: Session, term: str) -> list[dict]:
    q = db.query(models.Course).filter(_contains(models.Course.title, term))
    return [
        {"id": c.id, "title": c.title, "track": c.track, "duration_weeks": c.duration_weeks}
        for c in q.order_by(models.Course.title).limit(RESULT_LIMIT).all()
    ]
