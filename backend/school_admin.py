"""School-admin API: user and cohort management scoped to ONE school.

A school_admin is tied to a single school via users.school_id. Every query
here is filtered by the caller's own school_id (taken from their JWT's user
row, never from the request), so a school_admin can never see or change
another school's users or cohorts. Platform-wide oversight stays with the
`admin` role in admin.py; school_admin accounts are created there too
(POST /admin/schools/{school_id}/school-admins).

Lookups of another school's records answer 404 ("not found"), not 403, so
the API doesn't confirm that a given id exists at another school.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

import models
import schemas
from auth import require_role
from database import get_db
from search import search_courses, search_users

router = APIRouter(prefix="/school-admin", tags=["school-admin"])


def _require_school_admin(user: models.User = Depends(require_role("school_admin"))) -> models.User:
    # Defensive: a school_admin row with no school would turn "school_id ==
    # NULL" filters into "everyone with no school" (admins, parents).
    if user.school_id is None:
        raise HTTPException(403, "This school admin account isn't attached to a school.")
    return user


def _school_user(db: Session, user_id: int, school_id: int, role: str) -> models.User | None:
    user = db.get(models.User, user_id)
    if user is None or user.role != role or user.school_id != school_id:
        return None
    return user


@router.get("/users")
def list_users(
    role: str | None = None, db: Session = Depends(get_db),
    me: models.User = Depends(_require_school_admin),
):
    q = db.query(models.User).filter(models.User.school_id == me.school_id)
    if role is not None:
        q = q.filter(models.User.role == role)
    return [
        {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
         "cohort_id": u.cohort_id, "school_id": u.school_id}
        for u in q.all()
    ]


@router.get("/search")
def search(
    q: str = Query(..., min_length=1, max_length=100),
    db: Session = Depends(get_db), me: models.User = Depends(_require_school_admin),
):
    """Users: own school only (filtered inside the query). Courses: course
    content isn't school-specific -- the same titles are already public via
    GET /courses/{id} -- so every course title is searchable."""
    term = q.strip()
    if not term:
        return {"users": [], "courses": []}
    return {
        "users": search_users(db, term, school_id=me.school_id),
        "courses": search_courses(db, term),
    }


@router.get("/cohorts")
def list_cohorts(db: Session = Depends(get_db), me: models.User = Depends(_require_school_admin)):
    cohorts = db.query(models.Cohort).filter(models.Cohort.school_id == me.school_id).all()
    return [
        {"id": c.id, "track": c.track, "facilitator_id": c.facilitator_id,
         "facilitator_name": c.facilitator.name if c.facilitator else None}
        for c in cohorts
    ]


@router.post("/cohorts")
def create_cohort(
    body: schemas.SchoolAdminCohortIn, db: Session = Depends(get_db),
    me: models.User = Depends(_require_school_admin),
):
    facilitator = _school_user(db, body.facilitator_id, me.school_id, "facilitator")
    if facilitator is None:
        raise HTTPException(400, "facilitator_id must belong to a facilitator at your school.")
    cohort = models.Cohort(
        track=body.track, start_date=datetime.now(timezone.utc),
        facilitator_id=facilitator.id, school_id=me.school_id,
    )
    db.add(cohort)
    db.commit()
    db.refresh(cohort)
    return {"id": cohort.id, "track": cohort.track, "facilitator_id": cohort.facilitator_id,
            "school_id": cohort.school_id}


@router.post("/cohorts/{cohort_id}/enroll/{student_id}")
def enroll_student(
    cohort_id: int, student_id: int, db: Session = Depends(get_db),
    me: models.User = Depends(_require_school_admin),
):
    cohort = db.get(models.Cohort, cohort_id)
    if cohort is None:
        raise HTTPException(404, "No such cohort.")
    if cohort.school_id != me.school_id:
        raise HTTPException(403, "This cohort belongs to a different school.")
    student = _school_user(db, student_id, me.school_id, "student")
    if student is None:
        raise HTTPException(400, "student_id must belong to a student at your school.")
    student.cohort_id = cohort_id
    db.commit()
    return {"student_id": student_id, "cohort_id": cohort_id}
