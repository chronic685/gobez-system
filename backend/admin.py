"""Admin content-authoring and user/cohort management API.

The System Design Plan's User Roles & Permissions table says the Program/
Content Lead (Admin) role can "create and edit courses, modules, chapters,
quizzes, exams, and certificate rules." These routes cover that: every
piece of course content (course, module, chapter, chapter quiz, module
exam, final exam, assignment, and individual questions) can be created or
edited over the API, plus the user/cohort management an admin needs to
actually run a cohort (list users, stand up a cohort, enroll a student
into one).

There is still no content-authoring UI beyond the simple page at
/admin.html -- these are meant to be called from there, from the
auto-generated docs at /docs, or a tool like curl/Postman. Every route
requires a valid admin JWT (Authorization: Bearer <token>, from
POST /auth/login) -- see auth.py's require_role.

Typical order to build a brand-new course from scratch:
  1. POST /admin/courses                          -> course_id
  2. POST /admin/courses/{course_id}/modules       -> module_id (repeat per week)
  3. POST /admin/modules/{module_id}/chapters      -> chapter_id (repeat per chapter)
  4. POST /admin/chapters/{chapter_id}/quiz        -> attaches that chapter's quiz
  5. POST /admin/modules/{module_id}/assignment    -> attaches that module's assignment
  6. POST /admin/modules/{module_id}/exam          -> attaches that module's exam
  7. POST /admin/courses/{course_id}/final-exam    -> attaches the course's final exam
Use POST /admin/quizzes/{quiz_id}/questions afterward to grow any quiz's
question bank without creating a second quiz, and the PATCH routes to edit
a course's details, a chapter's lesson content, or a quiz's pass mark /
retake limit after the fact.

To stand up a cohort once accounts exist (via /auth/signup):
  1. GET  /admin/users?role=facilitator            -> find the facilitator's id
  2. POST /admin/cohorts                           -> cohort_id
  3. GET  /admin/users?role=student                 -> find each student's id
  4. POST /admin/cohorts/{cohort_id}/enroll/{student_id}  -> repeat per student
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

import models
import schemas
from auth import hash_password, require_role
from database import get_db
from search import search_courses, search_users

router = APIRouter(prefix="/admin", tags=["admin"])


def _validate_questions(questions: list[schemas.QuestionIn]) -> None:
    if not questions:
        return
    for q in questions:
        if len(q.choices) < 2:
            raise HTTPException(400, f"Question {q.text!r} needs at least 2 choices.")
        if not (0 <= q.correct_index < len(q.choices)):
            raise HTTPException(400, f"Question {q.text!r}: correct_index out of range for its choices.")


# ---------- Courses ----------

@router.post("/courses")
def create_course(body: schemas.AdminCourseIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    course = models.Course(title=body.title, track=body.track, duration_weeks=body.duration_weeks)
    db.add(course)
    db.commit()
    db.refresh(course)
    return {"id": course.id, "title": course.title, "track": course.track, "duration_weeks": course.duration_weeks}


@router.get("/courses")
def list_courses(db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    return [
        {
            "id": c.id,
            "title": c.title,
            "track": c.track,
            "duration_weeks": c.duration_weeks,
            "modules": len(c.modules),
        }
        for c in db.query(models.Course).all()
    ]


@router.patch("/courses/{course_id}")
def update_course(course_id: int, body: schemas.AdminCourseUpdateIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    course = db.get(models.Course, course_id)
    if course is None:
        raise HTTPException(404, "No such course.")
    if body.title is not None:
        course.title = body.title
    if body.track is not None:
        course.track = body.track
    if body.duration_weeks is not None:
        course.duration_weeks = body.duration_weeks
    db.commit()
    db.refresh(course)
    return {"id": course.id, "title": course.title, "track": course.track, "duration_weeks": course.duration_weeks}


# ---------- Modules ----------

@router.post("/courses/{course_id}/modules")
def create_module(course_id: int, body: schemas.AdminModuleIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    course = db.get(models.Course, course_id)
    if course is None:
        raise HTTPException(404, "No such course.")
    module = models.Module(course_id=course_id, week_number=body.week_number, title=body.title)
    db.add(module)
    db.commit()
    db.refresh(module)
    return {"id": module.id, "course_id": course_id, "week_number": module.week_number, "title": module.title}


# ---------- Chapters ----------

@router.post("/modules/{module_id}/chapters")
def create_chapter(module_id: int, body: schemas.AdminChapterIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    module = db.get(models.Module, module_id)
    if module is None:
        raise HTTPException(404, "No such module.")
    chapter = models.Chapter(
        module_id=module_id,
        order_index=body.order_index,
        title=body.title,
        lesson_content=body.lesson_content,
        video_url=body.video_url,
        visualize_description=body.visualize_description,
        visualize_notes=body.visualize_notes,
        visualize_svg=body.visualize_svg,
        real_life_text=body.real_life_text,
    )
    db.add(chapter)
    db.commit()
    db.refresh(chapter)
    return {"id": chapter.id, "module_id": module_id, "title": chapter.title}


@router.patch("/chapters/{chapter_id}")
def update_chapter(chapter_id: int, body: schemas.AdminChapterUpdateIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    chapter = db.get(models.Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(404, "No such chapter.")
    if body.title is not None:
        chapter.title = body.title
    if body.lesson_content is not None:
        chapter.lesson_content = body.lesson_content
    if body.video_url is not None:
        chapter.video_url = body.video_url
    if body.visualize_description is not None:
        chapter.visualize_description = body.visualize_description
    if body.visualize_notes is not None:
        chapter.visualize_notes = body.visualize_notes
    if body.visualize_svg is not None:
        chapter.visualize_svg = body.visualize_svg
    if body.real_life_text is not None:
        chapter.real_life_text = body.real_life_text
    db.commit()
    db.refresh(chapter)
    return {"id": chapter.id, "title": chapter.title}


# ---------- Quizzes & exams ----------

@router.post("/chapters/{chapter_id}/quiz")
def create_chapter_quiz(chapter_id: int, body: schemas.AdminQuizIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    chapter = db.get(models.Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(404, "No such chapter.")
    if chapter.quiz is not None:
        raise HTTPException(400, "This chapter already has a quiz -- add questions to it instead of creating a second one.")
    _validate_questions(body.questions)
    quiz = models.Quiz(
        type="chapter", pass_mark_percent=body.pass_mark_percent,
        max_retakes=body.max_retakes, chapter_id=chapter_id,
    )
    db.add(quiz)
    db.flush()
    for q in body.questions:
        db.add(models.Question(quiz_id=quiz.id, text=q.text, choices=q.choices, correct_index=q.correct_index))
    db.commit()
    db.refresh(quiz)
    return {"id": quiz.id, "type": quiz.type, "question_count": len(body.questions)}


@router.post("/modules/{module_id}/exam")
def create_module_exam(module_id: int, body: schemas.AdminQuizIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    module = db.get(models.Module, module_id)
    if module is None:
        raise HTTPException(404, "No such module.")
    existing = db.query(models.Quiz).filter_by(module_id=module_id, type="module").first()
    if existing is not None:
        raise HTTPException(400, "This module already has an exam -- add questions to it instead.")
    _validate_questions(body.questions)
    quiz = models.Quiz(
        type="module", pass_mark_percent=body.pass_mark_percent,
        max_retakes=body.max_retakes, module_id=module_id,
    )
    db.add(quiz)
    db.flush()
    for q in body.questions:
        db.add(models.Question(quiz_id=quiz.id, text=q.text, choices=q.choices, correct_index=q.correct_index))
    db.commit()
    db.refresh(quiz)
    return {"id": quiz.id, "type": quiz.type, "question_count": len(body.questions)}


@router.post("/courses/{course_id}/final-exam")
def create_final_exam(course_id: int, body: schemas.AdminQuizIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    course = db.get(models.Course, course_id)
    if course is None:
        raise HTTPException(404, "No such course.")
    existing = db.query(models.Quiz).filter_by(course_id=course_id, type="final").first()
    if existing is not None:
        raise HTTPException(400, "This course already has a final exam -- add questions to it instead.")
    _validate_questions(body.questions)
    quiz = models.Quiz(
        type="final", pass_mark_percent=body.pass_mark_percent,
        max_retakes=body.max_retakes, course_id=course_id,
    )
    db.add(quiz)
    db.flush()
    for q in body.questions:
        db.add(models.Question(quiz_id=quiz.id, text=q.text, choices=q.choices, correct_index=q.correct_index))
    db.commit()
    db.refresh(quiz)
    return {"id": quiz.id, "type": quiz.type, "question_count": len(body.questions)}


@router.post("/quizzes/{quiz_id}/questions")
def add_questions(quiz_id: int, body: schemas.AdminQuestionsAppendIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    quiz = db.get(models.Quiz, quiz_id)
    if quiz is None:
        raise HTTPException(404, "No such quiz.")
    _validate_questions(body.questions)
    for q in body.questions:
        db.add(models.Question(quiz_id=quiz_id, text=q.text, choices=q.choices, correct_index=q.correct_index))
    db.commit()
    db.refresh(quiz)
    return {"quiz_id": quiz_id, "question_count": len(quiz.questions)}


@router.patch("/quizzes/{quiz_id}")
def update_quiz(quiz_id: int, body: schemas.AdminQuizUpdateIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    quiz = db.get(models.Quiz, quiz_id)
    if quiz is None:
        raise HTTPException(404, "No such quiz.")
    if body.pass_mark_percent is not None:
        quiz.pass_mark_percent = body.pass_mark_percent
    if body.clear_max_retakes:
        quiz.max_retakes = None
    elif body.max_retakes is not None:
        quiz.max_retakes = body.max_retakes
    db.commit()
    db.refresh(quiz)
    return {"id": quiz.id, "pass_mark_percent": quiz.pass_mark_percent, "max_retakes": quiz.max_retakes}


# ---------- Assignments ----------

@router.post("/modules/{module_id}/assignment")
def create_assignment(module_id: int, body: schemas.AdminAssignmentIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    module = db.get(models.Module, module_id)
    if module is None:
        raise HTTPException(404, "No such module.")
    if module.assignment is not None:
        raise HTTPException(400, "This module already has an assignment.")
    assignment = models.Assignment(module_id=module_id, title=body.title, description=body.description)
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return {"id": assignment.id, "module_id": module_id, "title": assignment.title}


# ---------- Users & cohorts ----------

@router.get("/users")
def list_users(role: str | None = None, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    q = db.query(models.User)
    if role is not None:
        q = q.filter_by(role=role)
    return [
        {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
         "cohort_id": u.cohort_id, "school_id": u.school_id}
        for u in q.all()
    ]


@router.post("/cohorts")
def create_cohort(body: schemas.AdminCohortIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    facilitator = db.get(models.User, body.facilitator_id)
    if facilitator is None or facilitator.role != "facilitator":
        raise HTTPException(400, "facilitator_id must belong to an existing facilitator account.")
    if facilitator.school_id is None:
        raise HTTPException(400, "That facilitator isn't assigned to a school, so a cohort can't be created for them.")
    # A cohort belongs to its facilitator's school. If the caller also names a
    # school_id, it must be that same school.
    if body.school_id is not None and body.school_id != facilitator.school_id:
        raise HTTPException(400, "The facilitator must belong to the same school as the cohort.")
    cohort = models.Cohort(
        track=body.track, start_date=datetime.now(timezone.utc),
        facilitator_id=body.facilitator_id, school_id=facilitator.school_id,
    )
    db.add(cohort)
    db.commit()
    db.refresh(cohort)
    return {"id": cohort.id, "track": cohort.track, "facilitator_id": cohort.facilitator_id,
            "school_id": cohort.school_id}


@router.post("/cohorts/{cohort_id}/enroll/{student_id}")
def enroll_student(cohort_id: int, student_id: int, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    cohort = db.get(models.Cohort, cohort_id)
    if cohort is None:
        raise HTTPException(404, "No such cohort.")
    student = db.get(models.User, student_id)
    if student is None or student.role != "student":
        raise HTTPException(400, "student_id must belong to an existing student account.")
    if student.school_id != cohort.school_id:
        raise HTTPException(400, "A student can only be enrolled in a cohort at their own school.")
    student.cohort_id = cohort_id
    db.commit()
    return {"student_id": student_id, "cohort_id": cohort_id}


# ---------- Search ----------

@router.get("/search")
def search(
    q: str = Query(..., min_length=1, max_length=100),
    db: Session = Depends(get_db), _admin=Depends(require_role("admin")),
):
    """Case-insensitive partial match on user name/email and course title,
    across every school."""
    term = q.strip()
    if not term:
        return {"users": [], "courses": []}
    return {"users": search_users(db, term), "courses": search_courses(db, term)}


# ---------- Schools (platform admin only) ----------

@router.post("/schools")
def create_school(body: schemas.AdminSchoolIn, db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "School name can't be empty.")
    school = models.School(name=name, contact_email=body.contact_email)
    db.add(school)
    db.commit()
    db.refresh(school)
    return {"id": school.id, "name": school.name, "contact_email": school.contact_email}


@router.get("/schools")
def list_schools(db: Session = Depends(get_db), _admin=Depends(require_role("admin"))):
    return [
        {"id": s.id, "name": s.name, "contact_email": s.contact_email}
        for s in db.query(models.School).order_by(models.School.name).all()
    ]


@router.post("/schools/{school_id}/school-admins")
def create_school_admin(
    school_id: int, body: schemas.AdminSchoolAdminIn,
    db: Session = Depends(get_db), _admin=Depends(require_role("admin")),
):
    """The only way a school_admin account comes to exist -- self-signup is
    blocked for this role."""
    if db.get(models.School, school_id) is None:
        raise HTTPException(404, "No such school.")
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters.")
    if db.query(models.User).filter_by(email=body.email).first() is not None:
        raise HTTPException(400, "An account with that email already exists.")
    user = models.User(
        name=body.name, email=body.email, hashed_password=hash_password(body.password),
        role="school_admin", school_id=school_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "school_id": school_id}
