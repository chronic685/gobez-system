"""Tests for the Assessment Engine + Certification Logic (assessment.py)."""
import pytest

import assessment
import models


# ---------- grade_quiz_submission: scoring ----------

def test_scores_correct_answers_as_percent(db_session, users, course):
    quiz = course["quiz1"]  # 2 questions, correct answers are [1, 1]
    sub = assessment.grade_quiz_submission(db_session, users["student"].id, quiz.id, [1, 1])
    assert sub.score == 100.0
    assert sub.attempt_number == 1


def test_partial_score_rounds_to_one_decimal(db_session, users, course):
    quiz = course["quiz1"]
    sub = assessment.grade_quiz_submission(db_session, users["student"].id, quiz.id, [1, 0])
    assert sub.score == 50.0


def test_wrong_answer_count_is_rejected(db_session, users, course):
    quiz = course["quiz1"]
    with pytest.raises(assessment.AssessmentError, match="Expected 2 answers, got 1"):
        assessment.grade_quiz_submission(db_session, users["student"].id, quiz.id, [1])


def test_nonexistent_quiz_is_rejected(db_session, users, course):
    with pytest.raises(assessment.AssessmentError, match="No such quiz"):
        assessment.grade_quiz_submission(db_session, users["student"].id, 999999, [])


# ---------- retake limits ----------

def test_unlimited_retakes_on_chapter_quiz(db_session, users, course):
    quiz = course["quiz1"]
    student_id = users["student"].id
    for _ in range(5):
        assessment.grade_quiz_submission(db_session, student_id, quiz.id, [1, 1])
    # No error raised -- unlimited (max_retakes is None).


def test_module_exam_retake_limit_enforced(db_session, users, course):
    """max_retakes=1 on the fixture's module exam => 2 total attempts allowed."""
    student_id = users["student"].id
    # Pass both chapter quizzes first so the module exam gate opens.
    assessment.grade_quiz_submission(db_session, student_id, course["quiz1"].id, [1, 1])
    assessment.grade_quiz_submission(db_session, student_id, course["quiz2"].id, [1, 1])

    exam = course["module_exam"]  # 4 questions, all correct_index=0
    assessment.grade_quiz_submission(db_session, student_id, exam.id, [0, 0, 0, 0])
    assessment.grade_quiz_submission(db_session, student_id, exam.id, [1, 1, 1, 1])
    with pytest.raises(assessment.AssessmentError, match="No attempts left"):
        assessment.grade_quiz_submission(db_session, student_id, exam.id, [0, 0, 0, 0])


# ---------- gating ----------

def test_module_exam_blocked_until_chapters_passed(db_session, users, course):
    student_id = users["student"].id
    with pytest.raises(assessment.AssessmentError, match="Pass every chapter quiz"):
        assessment.grade_quiz_submission(db_session, student_id, course["module_exam"].id, [0, 0, 0, 0])


def test_module_exam_blocked_if_only_one_chapter_passed(db_session, users, course):
    student_id = users["student"].id
    assessment.grade_quiz_submission(db_session, student_id, course["quiz1"].id, [1, 1])
    # quiz2 left unattempted/failed.
    with pytest.raises(assessment.AssessmentError, match="Pass every chapter quiz"):
        assessment.grade_quiz_submission(db_session, student_id, course["module_exam"].id, [0, 0, 0, 0])


def test_final_exam_blocked_until_module_exams_passed(db_session, users, course):
    student_id = users["student"].id
    assessment.grade_quiz_submission(db_session, student_id, course["quiz1"].id, [1, 1])
    assessment.grade_quiz_submission(db_session, student_id, course["quiz2"].id, [1, 1])
    # Module exam not yet taken/passed.
    with pytest.raises(assessment.AssessmentError, match="Pass every module exam"):
        assessment.grade_quiz_submission(db_session, student_id, course["final_exam"].id, [0, 0, 0, 0])


def _pass_everything_but_assignment(db_session, users, course):
    student_id = users["student"].id
    assessment.grade_quiz_submission(db_session, student_id, course["quiz1"].id, [1, 1])
    assessment.grade_quiz_submission(db_session, student_id, course["quiz2"].id, [1, 1])
    assessment.grade_quiz_submission(db_session, student_id, course["module_exam"].id, [0, 0, 0, 0])
    assessment.grade_quiz_submission(db_session, student_id, course["final_exam"].id, [0, 0, 0, 0])


def test_final_exam_allowed_once_module_exams_passed(db_session, users, course):
    student_id = users["student"].id
    assessment.grade_quiz_submission(db_session, student_id, course["quiz1"].id, [1, 1])
    assessment.grade_quiz_submission(db_session, student_id, course["quiz2"].id, [1, 1])
    assessment.grade_quiz_submission(db_session, student_id, course["module_exam"].id, [0, 0, 0, 0])
    sub = assessment.grade_quiz_submission(db_session, student_id, course["final_exam"].id, [0, 0, 0, 0])
    assert sub.score == 100.0


# ---------- assignments ----------

def test_assignment_attempt_numbers_increment(db_session, users, course):
    student_id = users["student"].id
    first = assessment.submit_assignment(db_session, student_id, course["assignment"].id)
    second = assessment.submit_assignment(db_session, student_id, course["assignment"].id)
    assert first.attempt_number == 1
    assert second.attempt_number == 2
    assert first.score is None


def test_grade_assignment_rejects_out_of_range_score(db_session, users, course):
    student_id = users["student"].id
    sub = assessment.submit_assignment(db_session, student_id, course["assignment"].id)
    with pytest.raises(assessment.AssessmentError, match="between 0 and 4"):
        assessment.grade_assignment(db_session, sub.id, users["facilitator"].id, 5)


def test_facilitator_can_grade_own_cohort_student(db_session, users, course):
    student_id = users["student"].id
    sub = assessment.submit_assignment(db_session, student_id, course["assignment"].id)
    graded = assessment.grade_assignment(db_session, sub.id, users["facilitator"].id, 3)
    assert graded.score == 3
    assert graded.graded_by == users["facilitator"].id


def test_facilitator_cannot_grade_other_cohorts_student(db_session, users, course):
    student_id = users["student"].id
    sub = assessment.submit_assignment(db_session, student_id, course["assignment"].id)
    with pytest.raises(assessment.AssessmentError, match="not in a cohort you lead"):
        assessment.grade_assignment(db_session, sub.id, users["other_facilitator"].id, 3)


def test_admin_can_grade_any_student(db_session, users, course):
    student_id = users["student"].id
    sub = assessment.submit_assignment(db_session, student_id, course["assignment"].id)
    graded = assessment.grade_assignment(db_session, sub.id, users["admin"].id, 4)
    assert graded.score == 4


# ---------- certification ----------

def test_no_certificate_until_every_condition_met(db_session, users, course):
    _pass_everything_but_assignment(db_session, users, course)
    cert = assessment.check_and_issue_certificate(db_session, users["student"].id, course["course"].id)
    assert cert is None  # assignment not yet graded >= 2


def test_certificate_issued_once_last_condition_met(db_session, users, course):
    student_id = users["student"].id
    _pass_everything_but_assignment(db_session, users, course)
    sub = assessment.submit_assignment(db_session, student_id, course["assignment"].id)
    assessment.grade_assignment(db_session, sub.id, users["facilitator"].id, 2)

    cert = assessment.check_and_issue_certificate(db_session, student_id, course["course"].id)
    assert cert is not None
    assert cert.verification_id is not None


def test_certificate_issuance_is_idempotent(db_session, users, course):
    student_id = users["student"].id
    _pass_everything_but_assignment(db_session, users, course)
    sub = assessment.submit_assignment(db_session, student_id, course["assignment"].id)
    assessment.grade_assignment(db_session, sub.id, users["facilitator"].id, 2)

    first = assessment.check_and_issue_certificate(db_session, student_id, course["course"].id)
    second = assessment.check_and_issue_certificate(db_session, student_id, course["course"].id)
    assert first.id == second.id
    assert first.verification_id == second.verification_id


def test_low_assignment_score_blocks_certificate(db_session, users, course):
    student_id = users["student"].id
    _pass_everything_but_assignment(db_session, users, course)
    sub = assessment.submit_assignment(db_session, student_id, course["assignment"].id)
    assessment.grade_assignment(db_session, sub.id, users["facilitator"].id, 1)  # below 2

    cert = assessment.check_and_issue_certificate(db_session, student_id, course["course"].id)
    assert cert is None


# ---------- course_progress ----------

def test_course_progress_reflects_best_score_and_status(db_session, users, course):
    student_id = users["student"].id
    assessment.grade_quiz_submission(db_session, student_id, course["quiz1"].id, [0, 0])  # 0%
    assessment.grade_quiz_submission(db_session, student_id, course["quiz1"].id, [1, 1])  # 100%, best kept

    progress = assessment.course_progress(db_session, student_id, course["course"].id)
    chapter_one = progress["modules"][0]["chapters"][0]
    assert chapter_one["best_score"] == 100.0
    assert chapter_one["quiz_passed"] is True
    assert progress["certificate_issued"] is False


def test_course_progress_assignment_status_not_submitted(db_session, users, course):
    progress = assessment.course_progress(db_session, users["student"].id, course["course"].id)
    assert progress["modules"][0]["assignment_status"] == "not submitted"
