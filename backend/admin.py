"""Admin content-authoring API.

The System Design Plan's User Roles & Permissions table says the Program/
Content Lead (Admin) role can "create and edit courses, modules, chapters,
quizzes, exams, and certificate rules." Only the *structure* and the first
course's *seed data* got built for that -- there was no way to add a course
without writing a new Python script like seed_data.py. These routes close
that gap: every piece of course content (course, module, chapter, chapter
quiz, module exam, final exam, assignment, and individual questions) can be
created or edited over the API instead.

There is still no content-authoring UI -- these are meant to be called from
the auto-generated docs at /docs, or a tool like curl/Postman. Every route
requires an existing user with role "admin" (passed as admin_id in the
request body, or as a query parameter on the one GET route), the same
_require_role pattern main.py uses for everything else. seed_data.py seeds
one demo admin for trying these out.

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
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from database import get_db

router = APIRouter(prefix="/admin", tags=["admin"])


def _require_admin(db: Session, admin_id: int) -> models.User:
    user = db.get(models.User, admin_id)
    if user is None:
        raise HTTPException(404, "No such user.")
    if user.role != "admin":
        raise HTTPException(403, f"Role '{user.role}' cannot administer content.")
    return user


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
def create_course(body: schemas.AdminCourseIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
    course = models.Course(title=body.title, track=body.track, duration_weeks=body.duration_weeks)
    db.add(course)
    db.commit()
    db.refresh(course)
    return {"id": course.id, "title": course.title, "track": course.track, "duration_weeks": course.duration_weeks}


@router.get("/courses")
def list_courses(admin_id: int, db: Session = Depends(get_db)):
    _require_admin(db, admin_id)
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
def update_course(course_id: int, body: schemas.AdminCourseUpdateIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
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
def create_module(course_id: int, body: schemas.AdminModuleIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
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
def create_chapter(module_id: int, body: schemas.AdminChapterIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
    module = db.get(models.Module, module_id)
    if module is None:
        raise HTTPException(404, "No such module.")
    chapter = models.Chapter(
        module_id=module_id,
        order_index=body.order_index,
        title=body.title,
        lesson_content=body.lesson_content,
    )
    db.add(chapter)
    db.commit()
    db.refresh(chapter)
    return {"id": chapter.id, "module_id": module_id, "title": chapter.title}


@router.patch("/chapters/{chapter_id}")
def update_chapter(chapter_id: int, body: schemas.AdminChapterUpdateIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
    chapter = db.get(models.Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(404, "No such chapter.")
    if body.title is not None:
        chapter.title = body.title
    if body.lesson_content is not None:
        chapter.lesson_content = body.lesson_content
    db.commit()
    db.refresh(chapter)
    return {"id": chapter.id, "title": chapter.title}


# ---------- Quizzes & exams ----------

@router.post("/chapters/{chapter_id}/quiz")
def create_chapter_quiz(chapter_id: int, body: schemas.AdminQuizIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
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
def create_module_exam(module_id: int, body: schemas.AdminQuizIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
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
def create_final_exam(course_id: int, body: schemas.AdminQuizIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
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
def add_questions(quiz_id: int, body: schemas.AdminQuestionsAppendIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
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
def update_quiz(quiz_id: int, body: schemas.AdminQuizUpdateIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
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
def create_assignment(module_id: int, body: schemas.AdminAssignmentIn, db: Session = Depends(get_db)):
    _require_admin(db, body.admin_id)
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
