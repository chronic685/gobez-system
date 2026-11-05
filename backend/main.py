"""Gobez Systems prototype API.

Implements, against one real course ('Learning How to Learn & Think'), the
Assessment Engine, Certification Logic, Progress Tracking, and the role
boundaries from the System Design Plan's User Roles & Permissions table.

Run:
    uvicorn main:app --reload --port 8000
Docs:
    http://localhost:8000/docs
"""
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

import models
import schemas
import assessment
import admin
from database import Base, engine, get_db

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Gobez Systems Prototype")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)
app.include_router(admin.router)


def _require_role(db: Session, user_id: int, *roles: str) -> models.User:
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(404, "No such user.")
    if user.role not in roles:
        raise HTTPException(403, f"Role '{user.role}' cannot do this.")
    return user


# ---------- Course browsing (student-facing) ----------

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
def submit_quiz(quiz_id: int, body: schemas.QuizSubmitIn, db: Session = Depends(get_db)):
    _require_role(db, body.student_id, "student")
    quiz = db.get(models.Quiz, quiz_id)
    if quiz is None:
        raise HTTPException(404, "No such quiz.")
    try:
        submission = assessment.grade_quiz_submission(db, body.student_id, quiz_id, body.answers)
    except assessment.AssessmentError as exc:
        raise HTTPException(400, str(exc))

    certificate = None
    if quiz.type == "final":
        course_id = quiz.course_id
        certificate = assessment.check_and_issue_certificate(db, body.student_id, course_id)

    return schemas.QuizSubmitOut(
        submission_id=submission.id,
        score_percent=submission.score,
        passed=submission.score >= quiz.pass_mark_percent,
        attempt_number=submission.attempt_number,
        certificate_issued=certificate is not None,
        verification_id=certificate.verification_id if certificate else None,
    )


@app.post("/assignments/{assignment_id}/submit")
def submit_assignment(assignment_id: int, body: schemas.AssignmentSubmitIn, db: Session = Depends(get_db)):
    _require_role(db, body.student_id, "student")
    assignment = db.get(models.Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(404, "No such assignment.")
    submission = assessment.submit_assignment(db, body.student_id, assignment_id)
    return {"submission_id": submission.id, "status": "pending grade"}


@app.post("/submissions/{submission_id}/grade")
def grade_assignment(submission_id: int, body: schemas.AssignmentGradeIn, db: Session = Depends(get_db)):
    _require_role(db, body.facilitator_id, "facilitator", "admin")
    try:
        submission = assessment.grade_assignment(db, submission_id, body.facilitator_id, body.score)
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
        "certificate_issued": certificate is not None,
        "verification_id": certificate.verification_id if certificate else None,
    }


# ---------- Progress & dashboards ----------

@app.get("/students/{student_id}/courses/{course_id}/progress")
def student_progress(student_id: int, course_id: int, db: Session = Depends(get_db)):
    _require_role(db, student_id, "student")
    return assessment.course_progress(db, student_id, course_id)


@app.get("/facilitator/{facilitator_id}/cohorts/{cohort_id}/overview")
def facilitator_overview(facilitator_id: int, cohort_id: int, db: Session = Depends(get_db)):
    facilitator = _require_role(db, facilitator_id, "facilitator", "admin")
    cohort = db.get(models.Cohort, cohort_id)
    if cohort is None:
        raise HTTPException(404, "No such cohort.")
    if facilitator.role == "facilitator" and cohort.facilitator_id != facilitator_id:
        raise HTTPException(403, "You don't lead this cohort.")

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


@app.get("/parents/{parent_id}/child-progress")
def parent_view(parent_id: int, db: Session = Depends(get_db)):
    """Attendance/completion/certificate only -- no scores, no quiz content,
    per the User Roles & Permissions table."""
    parent = _require_role(db, parent_id, "parent")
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
