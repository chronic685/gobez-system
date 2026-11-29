"""Assessment Engine + Certification Logic — the two System Design Plan
sections this module implements in code:

Assessment Engine
  chapter quiz : pass 70%, unlimited retakes, best score kept
  module exam  : pass 70%, up to 2 retakes (3 attempts total), requires every
                 chapter quiz in that module already passed
  final exam   : pass 70%, up to 2 retakes, requires every module exam in the
                 course already passed

Certification Logic
  issued automatically once: every chapter quiz passed, every module exam
  passed, the final exam passed, and every assignment graded >= 2 (of 4).
"""
from sqlalchemy.orm import Session

import models


class AssessmentError(Exception):
    """Raised when a submission is not allowed yet (gate not met, retakes used up)."""


def _attempts_so_far(db: Session, student_id: int, quiz_id: int) -> int:
    return (
        db.query(models.Submission)
        .filter_by(student_id=student_id, quiz_id=quiz_id)
        .count()
    )


def _best_score(db: Session, student_id: int, quiz_id: int) -> float | None:
    rows = (
        db.query(models.Submission)
        .filter_by(student_id=student_id, quiz_id=quiz_id)
        .all()
    )
    return max((r.score for r in rows), default=None)


def _passed_quiz(db: Session, student_id: int, quiz: models.Quiz) -> bool:
    best = _best_score(db, student_id, quiz.id)
    return best is not None and best >= quiz.pass_mark_percent


def _module_chapters_passed(db: Session, student_id: int, module: models.Module) -> bool:
    for chapter in module.chapters:
        if chapter.quiz is None:
            continue
        if not _passed_quiz(db, student_id, chapter.quiz):
            return False
    return True


def _course_module_exams_passed(db: Session, student_id: int, course: models.Course) -> bool:
    for module in course.modules:
        module_exam = (
            db.query(models.Quiz)
            .filter_by(module_id=module.id, type="module")
            .first()
        )
        if module_exam is None:
            continue
        if not _passed_quiz(db, student_id, module_exam):
            return False
    return True


def grade_quiz_submission(
    db: Session, student_id: int, quiz_id: int, answers: list[int]
) -> models.Submission:
    """Auto-grades a chapter quiz, module exam, or final exam attempt."""
    quiz = db.get(models.Quiz, quiz_id)
    if quiz is None:
        raise AssessmentError("No such quiz.")

    # Gate: module exam needs every chapter quiz in that module passed.
    if quiz.type == "module":
        module = db.get(models.Module, quiz.module_id)
        if not _module_chapters_passed(db, student_id, module):
            raise AssessmentError(
                "Pass every chapter quiz in this module before taking the module exam."
            )

    # Gate: final exam needs every module exam in the course passed.
    if quiz.type == "final":
        course = db.get(models.Course, quiz.course_id)
        if not _course_module_exams_passed(db, student_id, course):
            raise AssessmentError(
                "Pass every module exam in this course before taking the final exam."
            )

    # Retake limit. quiz.max_retakes is the single source of truth (None =
    # unlimited, as seeded for chapter quizzes; 2 for module/final exams) --
    # it is not duplicated or second-guessed anywhere else in this module.
    if quiz.max_retakes is not None:
        attempts_used = _attempts_so_far(db, student_id, quiz_id)
        if attempts_used >= quiz.max_retakes + 1:
            raise AssessmentError(
                f"No attempts left — {quiz.max_retakes} retakes already used."
            )

    questions = quiz.questions
    if len(answers) != len(questions):
        raise AssessmentError(
            f"Expected {len(questions)} answers, got {len(answers)}."
        )
    correct = sum(
        1
        for q, a in zip(questions, answers)
        if a == q.correct_index
    )
    percent = round(100 * correct / len(questions), 1) if questions else 0.0

    submission = models.Submission(
        student_id=student_id,
        quiz_id=quiz_id,
        score=percent,
        attempt_number=_attempts_so_far(db, student_id, quiz_id) + 1,
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)
    return submission


def submit_assignment(
    db: Session, student_id: int, assignment_id: int
) -> models.Submission:
    """Records a student's assignment submission, ungraded until a facilitator scores it."""
    prior_attempts = (
        db.query(models.Submission)
        .filter_by(student_id=student_id, assignment_id=assignment_id)
        .count()
    )
    submission = models.Submission(
        student_id=student_id,
        assignment_id=assignment_id,
        score=None,
        attempt_number=prior_attempts + 1,
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)
    return submission


def grade_assignment(
    db: Session, submission_id: int, facilitator_id: int, score: float
) -> models.Submission:
    """Facilitator (or admin) grades an assignment on the 0-4 rubric.

    A facilitator may only grade students in a cohort they actually lead;
    an admin can grade anyone. The caller's role was already checked by
    main.py's _require_role before this is called.
    """
    if not 0 <= score <= 4:
        raise AssessmentError("Assignment score must be between 0 and 4.")
    submission = db.get(models.Submission, submission_id)
    if submission is None or submission.assignment_id is None:
        raise AssessmentError("No such assignment submission.")

    grader = db.get(models.User, facilitator_id)
    if grader is not None and grader.role == "facilitator":
        student = db.get(models.User, submission.student_id)
        cohort = db.get(models.Cohort, student.cohort_id) if student and student.cohort_id else None
        if cohort is None or cohort.facilitator_id != facilitator_id:
            raise AssessmentError("This student is not in a cohort you lead.")

    submission.score = score
    submission.graded_by = facilitator_id
    db.commit()
    db.refresh(submission)
    return submission


def check_and_issue_certificate(
    db: Session, student_id: int, course_id: int
) -> models.Certificate | None:
    """Issues a certificate the moment every condition is met; idempotent."""
    existing = (
        db.query(models.Certificate)
        .filter_by(student_id=student_id, course_id=course_id)
        .first()
    )
    if existing:
        return existing

    course = db.get(models.Course, course_id)
    if course is None:
        return None

    # Every chapter quiz passed.
    for module in course.modules:
        if not _module_chapters_passed(db, student_id, module):
            return None

    # Every module exam passed.
    if not _course_module_exams_passed(db, student_id, course):
        return None

    # Final exam passed.
    final_exam = db.query(models.Quiz).filter_by(course_id=course_id, type="final").first()
    if final_exam is None or not _passed_quiz(db, student_id, final_exam):
        return None

    # Every assignment graded >= 2.
    for module in course.modules:
        if module.assignment is None:
            continue
        best = (
            db.query(models.Submission)
            .filter_by(student_id=student_id, assignment_id=module.assignment.id)
            .filter(models.Submission.score.isnot(None))
            .order_by(models.Submission.score.desc())
            .first()
        )
        if best is None or best.score < 2:
            return None

    certificate = models.Certificate(student_id=student_id, course_id=course_id)
    db.add(certificate)
    db.commit()
    db.refresh(certificate)
    return certificate


def course_progress(db: Session, student_id: int, course_id: int) -> dict:
    """Powers the student dashboard described in Progress Tracking & Reporting."""
    course = db.get(models.Course, course_id)
    modules_out = []
    for module in course.modules:
        chapters_out = []
        for chapter in module.chapters:
            # A chapter with no quiz (the normal case now that assessment
            # happens only at the module exam / final exam) has nothing to
            # block on, so it reads as already "passed" here -- this keeps
            # it consistent with _module_chapters_passed's own skip-if-none
            # rule, so a module's exam isn't permanently stuck "locked"
            # just because its chapters were never given quizzes.
            passed = chapter.quiz is None or _passed_quiz(db, student_id, chapter.quiz)
            best = _best_score(db, student_id, chapter.quiz.id) if chapter.quiz else None
            chapters_out.append(
                {"chapter": chapter.title, "quiz_passed": passed, "best_score": best}
            )
        module_exam = db.query(models.Quiz).filter_by(module_id=module.id, type="module").first()
        assignment_submission = None
        if module.assignment:
            # Best GRADED score, not merely the most recent submission --
            # the same rule check_and_issue_certificate uses, so a student
            # who resubmits and improves their score doesn't appear to
            # regress on the dashboard just because a later, lower-scored
            # attempt has a higher id. An ungraded resubmission still shows
            # as "pending grade" since graded ones are preferred below.
            assignment_submission = (
                db.query(models.Submission)
                .filter_by(student_id=student_id, assignment_id=module.assignment.id)
                .filter(models.Submission.score.isnot(None))
                .order_by(models.Submission.score.desc())
                .first()
                or db.query(models.Submission)
                .filter_by(student_id=student_id, assignment_id=module.assignment.id)
                .order_by(models.Submission.id.desc())
                .first()
            )
        modules_out.append(
            {
                "module": module.title,
                "chapters": chapters_out,
                "module_exam_passed": module_exam is not None
                and _passed_quiz(db, student_id, module_exam),
                "assignment_status": (
                    "not submitted"
                    if assignment_submission is None
                    else "pending grade"
                    if assignment_submission.score is None
                    else f"graded {assignment_submission.score}/4"
                ),
            }
        )
    final_exam = db.query(models.Quiz).filter_by(course_id=course_id, type="final").first()
    certificate = (
        db.query(models.Certificate).filter_by(student_id=student_id, course_id=course_id).first()
    )
    return {
        "course": course.title,
        "modules": modules_out,
        "final_exam_passed": final_exam is not None and _passed_quiz(db, student_id, final_exam),
        "certificate_issued": certificate is not None,
        "verification_id": certificate.verification_id if certificate else None,
    }
