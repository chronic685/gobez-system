"""Gobez Systems prototype API.

Implements, against one real course ('Learning How to Learn & Think'), the
Assessment Engine, Certification Logic, Progress Tracking, and the role
boundaries from the System Design Plan's User Roles & Permissions table.

Authentication: real signup/login with hashed passwords and JWTs (see
auth.py) -- every endpoint that acts as a particular user (submitting a
quiz, grading one, viewing a dashboard) takes that user's identity from
their Authorization: Bearer <token> header, never from a number in the
request. Course-browsing and certificate verification stay public reads,
as documented in the README.

Run:
    uvicorn main:app --reload --port 8000
Docs:
    http://localhost:8000/docs
"""
import logging
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.orm import Session

import observability
import security
import models
import schemas
import assessment
import admin
import school_admin
from auth import create_access_token, get_current_user, hash_password, require_role, verify_password
from database import get_db
from grading import letter_grade

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

# No Base.metadata.create_all() here: the schema comes from Alembic migrations
# (run `alembic upgrade head` once, and again after pulling a new migration).

app = FastAPI(title="Gobez Systems Prototype")
# Middleware order: the LAST one added is the OUTERMOST. Request logging goes
# in first (innermost) so it sees the app's real result, including unhandled
# exceptions, which it turns into a generic 500 while logging the traceback.
# CORS and the security headers wrap it, so even a 500 carries them.
observability.configure_logging()
app.add_middleware(observability.RequestLoggingMiddleware)

# CORS: only the origins listed in ALLOWED_ORIGINS (default: localhost). The
# bundled frontend is same-origin and doesn't need CORS at all. Auth uses a
# Bearer header, not cookies, so credentials are not enabled.
app.add_middleware(
    CORSMiddleware,
    allow_origins=security.allowed_origins(),
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(security.SecurityHeadersMiddleware)
app.state.limiter = security.limiter
app.add_exception_handler(RateLimitExceeded, security.rate_limit_handler)
app.include_router(admin.router)
app.include_router(school_admin.router)


# ---------- Health ----------

@app.get("/health")
def health(db: Session = Depends(get_db)):
    """For the host's health check / uptime monitors. No auth, never
    rate-limited. 200 only if the database actually answers a query; on any
    failure it returns 503 with a fixed body (the cause goes to the log, not
    to whoever is probing)."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        observability.log_event(observability.error_log, logging.ERROR, "health_check_failed", exc_info=True)
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ok"}


# ---------- Auth ----------

@app.post("/auth/signup", response_model=schemas.TokenOut)
@security.limiter.limit(security.SIGNUP_RATE_LIMIT)
def signup(request: Request, body: schemas.SignupIn, db: Session = Depends(get_db)):
    if body.role not in ("student", "facilitator", "parent"):
        raise HTTPException(
            400,
            "Self-signup is only for student, facilitator, or parent accounts "
            "(admin and school_admin accounts are created by the platform admin).",
        )
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters.")
    if db.query(models.User).filter_by(email=body.email).first() is not None:
        raise HTTPException(400, "An account with that email already exists.")

    # Students and facilitators belong to exactly one school. A parent's school
    # is implied by their child, so parents keep school_id null (and any
    # school_id sent with a parent signup is ignored).
    school_id = None
    if body.role in ("student", "facilitator"):
        if body.school_id is None:
            raise HTTPException(400, "school_id is required for student and facilitator signup.")
        if db.get(models.School, body.school_id) is None:
            raise HTTPException(400, "school_id does not refer to an existing school.")
        school_id = body.school_id

    parent_of_id = None
    if body.role == "parent":
        if not body.child_email:
            raise HTTPException(400, "Parents must provide their child's account email (child_email).")
        child = db.query(models.User).filter_by(email=body.child_email, role="student").first()
        if child is None:
            raise HTTPException(404, "No student account found with that email.")
        parent_of_id = child.id

    user = models.User(
        name=body.name,
        email=body.email,
        hashed_password=hash_password(body.password),
        role=body.role,
        school_id=school_id,
        parent_of_id=parent_of_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return schemas.TokenOut(
        access_token=create_access_token(user.id), user_id=user.id, name=user.name, role=user.role
    )


@app.post("/auth/login", response_model=schemas.TokenOut)
@security.limiter.limit(security.LOGIN_RATE_LIMIT)
def login(request: Request, body: schemas.LoginIn, db: Session = Depends(get_db)):
    user = db.query(models.User).filter_by(email=body.email).first()
    if user is None or user.hashed_password is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(401, "Incorrect email or password.")
    return schemas.TokenOut(
        access_token=create_access_token(user.id), user_id=user.id, name=user.name, role=user.role
    )


@app.get("/auth/me")
def whoami(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    out = {"id": user.id, "name": user.name, "role": user.role, "email": user.email,
           "school_id": user.school_id}
    if user.role == "facilitator":
        # So the frontend can go straight to a cohort overview without a
        # separate "list my cohorts" round trip.
        out["cohort_ids"] = [c.id for c in db.query(models.Cohort).filter_by(facilitator_id=user.id).all()]
    return out


# ---------- Schools (public, so a signup form can show a picker) ----------

@app.get("/schools")
def list_schools(db: Session = Depends(get_db)):
    schools = db.query(models.School).order_by(models.School.name).all()
    return [{"id": s.id, "name": s.name} for s in schools]


# ---------- Course browsing (public reads -- see README's "Roles" section) ----------

@app.get("/courses/{course_id}")
def get_course(course_id: int, db: Session = Depends(get_db)):
    course = db.get(models.Course, course_id)
    if course is None:
        raise HTTPException(404, "No such course.")

    def module_exam_id(module):
        exam = db.query(models.Quiz).filter_by(module_id=module.id, type="module").first()
        return exam.id if exam else None

    final_exam = db.query(models.Quiz).filter_by(course_id=course.id, type="final").first()

    return {
        "id": course.id,
        "title": course.title,
        "track": course.track,
        "duration_weeks": course.duration_weeks,
        "final_exam_id": final_exam.id if final_exam else None,
        "modules": [
            {
                "id": m.id,
                "week_number": m.week_number,
                "title": m.title,
                "module_exam_id": module_exam_id(m),
                "chapters": [
                    {"id": c.id, "title": c.title, "quiz_id": c.quiz.id if c.quiz else None}
                    for c in m.chapters
                ],
                "assignment": (
                    {"id": m.assignment.id, "title": m.assignment.title}
                    if m.assignment
                    else None
                ),
            }
            for m in course.modules
        ],
    }


@app.get("/chapters/{chapter_id}")
def get_chapter(chapter_id: int, db: Session = Depends(get_db)):
    chapter = db.get(models.Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(404, "No such chapter.")
    quiz = chapter.quiz
    return {
        "id": chapter.id,
        "title": chapter.title,
        "lesson_content": chapter.lesson_content,
        "video_url": chapter.video_url,
        "visualize_description": chapter.visualize_description,
        "visualize_notes": chapter.visualize_notes,
        "visualize_svg": chapter.visualize_svg,
        "real_life_text": chapter.real_life_text,
        "quiz": None
        if quiz is None
        else {
            "id": quiz.id,
            "pass_mark_percent": quiz.pass_mark_percent,
            "questions": [
                {"id": question.id, "text": question.text, "choices": question.choices}
                for question in quiz.questions
            ],
        },
    }


@app.get("/quizzes/{quiz_id}")
def get_quiz(quiz_id: int, db: Session = Depends(get_db)):
    """Used for module/final exams, which don't hang off a single chapter page."""
    quiz = db.get(models.Quiz, quiz_id)
    if quiz is None:
        raise HTTPException(404, "No such quiz.")
    return {
        "id": quiz.id,
        "type": quiz.type,
        "pass_mark_percent": quiz.pass_mark_percent,
        "questions": [
            {"id": question.id, "text": question.text, "choices": question.choices}
            for question in quiz.questions
        ],
    }


# ---------- Assessment engine ----------

@app.post("/quizzes/{quiz_id}/submit", response_model=schemas.QuizSubmitOut)
def submit_quiz(
    quiz_id: int, body: schemas.QuizSubmitIn, db: Session = Depends(get_db),
    student: models.User = Depends(require_role("student")),
):
    quiz = db.get(models.Quiz, quiz_id)
    if quiz is None:
        raise HTTPException(404, "No such quiz.")
    try:
        submission = assessment.grade_quiz_submission(db, student.id, quiz_id, body.answers)
    except assessment.AssessmentError as exc:
        raise HTTPException(400, str(exc))

    certificate = None
    if quiz.type == "final":
        certificate = assessment.check_and_issue_certificate(db, student.id, quiz.course_id)

    return schemas.QuizSubmitOut(
        submission_id=submission.id,
        score_percent=submission.score,
        grade=letter_grade(submission.score, "quiz"),
        passed=submission.score >= quiz.pass_mark_percent,
        attempt_number=submission.attempt_number,
        certificate_issued=certificate is not None,
        verification_id=certificate.verification_id if certificate else None,
    )


@app.post("/assignments/{assignment_id}/submit")
def submit_assignment(
    assignment_id: int, db: Session = Depends(get_db),
    student: models.User = Depends(require_role("student")),
):
    found = db.get(models.Assignment, assignment_id)
    if found is None:
        raise HTTPException(404, "No such assignment.")
    submission = assessment.submit_assignment(db, student.id, assignment_id)
    return {"submission_id": submission.id, "status": "pending grade"}


@app.post("/submissions/{submission_id}/grade")
def grade_assignment(
    submission_id: int, body: schemas.AssignmentGradeIn, db: Session = Depends(get_db),
    grader: models.User = Depends(require_role("facilitator", "admin")),
):
    try:
        submission = assessment.grade_assignment(db, submission_id, grader.id, body.score)
    except assessment.AssessmentError as exc:
        raise HTTPException(400, str(exc))

    # An assignment grade can be the last missing piece for a certificate.
    sub_record = db.get(models.Submission, submission_id)
    assignment = db.get(models.Assignment, sub_record.assignment_id)
    course_id = assignment.module.course_id
    certificate = assessment.check_and_issue_certificate(db, sub_record.student_id, course_id)

    return {
        "submission_id": submission.id,
        "score": submission.score,
        "grade": letter_grade(submission.score, "assignment"),
        "certificate_issued": certificate is not None,
        "verification_id": certificate.verification_id if certificate else None,
    }


# ---------- Progress & dashboards ----------

@app.get("/me/progress/{course_id}")
def student_progress(
    course_id: int, db: Session = Depends(get_db),
    student: models.User = Depends(require_role("student")),
):
    return assessment.course_progress(db, student.id, course_id)


@app.get("/facilitator/cohorts/{cohort_id}/overview")
def facilitator_overview(
    cohort_id: int, db: Session = Depends(get_db),
    facilitator: models.User = Depends(require_role("facilitator", "school_admin", "admin")),
):
    cohort = db.get(models.Cohort, cohort_id)
    if cohort is None:
        raise HTTPException(404, "No such cohort.")
    if facilitator.role == "facilitator" and cohort.facilitator_id != facilitator.id:
        raise HTTPException(403, "You don't lead this cohort.")
    # A school_admin may view any cohort in their own school, and no other.
    if facilitator.role == "school_admin" and cohort.school_id != facilitator.school_id:
        raise HTTPException(403, "This cohort belongs to a different school.")

    students = db.query(models.User).filter_by(role="student", cohort_id=cohort_id).all()
    # Prototype has one course per track; a real multi-course system would
    # need an explicit Cohort<->Course enrollment instead of matching track.
    course = db.query(models.Course).filter_by(track=cohort.track).first()
    if course is None:
        raise HTTPException(404, "No course found for this cohort's track.")

    return {
        "cohort_id": cohort_id,
        "course": course.title,
        "students": [
            {"student_id": s.id, "name": s.name, **assessment.course_progress(db, s.id, course.id)}
            for s in students
        ],
    }


@app.get("/me/child-progress")
def parent_view(
    db: Session = Depends(get_db), parent: models.User = Depends(require_role("parent")),
):
    """Attendance/completion/certificate only -- no scores, no quiz content,
    per the User Roles & Permissions table."""
    child = db.get(models.User, parent.parent_of_id)
    if child is None:
        raise HTTPException(404, "No linked child found.")
    course = db.query(models.Course).first()
    progress = assessment.course_progress(db, child.id, course.id)
    modules_done = sum(
        1 for m in progress["modules"]
        if m["module_exam_passed"] and all(c["quiz_passed"] for c in m["chapters"])
    )
    return {
        "child_name": child.name,
        "course": progress["course"],
        "modules_completed": modules_done,
        "modules_total": len(progress["modules"]),
        "certificate_issued": progress["certificate_issued"],
    }


@app.get("/certificates/verify/{verification_id}")
def verify_certificate(verification_id: str, db: Session = Depends(get_db)):
    """Public endpoint -- only confirms validity, name, course, and date."""
    cert = db.query(models.Certificate).filter_by(verification_id=verification_id).first()
    if cert is None:
        raise HTTPException(404, "No certificate with that ID.")
    student = db.get(models.User, cert.student_id)
    course = db.get(models.Course, cert.course_id)
    return {
        "valid": True,
        "student_name": student.name,
        "course": course.title,
        "issue_date": cert.issue_date.date().isoformat(),
        "verification_id": cert.verification_id,
    }


app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
