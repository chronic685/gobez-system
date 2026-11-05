"""Letter grades: boundary values for both scales, and that the API exposes
the computed grade (it is never stored on Submission)."""
import pytest

import models
from grading import letter_grade


@pytest.mark.parametrize("score,letter", [
    (100, "A+"), (97, "A+"), (96.9, "A"),
    (93, "A"), (92.9, "A-"), (90, "A-"), (89.9, "B+"),
    (87, "B+"), (86.9, "B"), (83, "B"), (82.9, "B-"), (80, "B-"), (79.9, "C+"),
    (77, "C+"), (76.9, "C"), (73, "C"), (72.9, "C-"),
    (70, "C-"),          # the quiz pass mark is exactly C-
    (69.9, "D"), (60, "D"), (59.9, "F"), (0, "F"),
])
def test_quiz_percent_boundaries(score, letter):
    assert letter_grade(score, "quiz") == letter


@pytest.mark.parametrize("score,letter", [
    (4, "A+"), (3.9, "A+"), (3.8, "A"), (3.7, "A"), (3.6, "A-"), (3.5, "A-"),
    (3.4, "B+"), (3.2, "B+"), (3.1, "B"), (3, "B"), (2.9, "B-"), (2.7, "B-"),
    (2.6, "C+"), (2.4, "C+"), (2.3, "C"), (2.2, "C"), (2.1, "C-"),
    (2, "C-"),           # the certificate's assignment minimum is exactly C-
    (1.9, "D"), (1, "D"), (0.9, "F"), (0, "F"),
])
def test_assignment_rubric_boundaries(score, letter):
    assert letter_grade(score, "assignment") == letter


def test_pass_lines_agree_across_scales():
    assert letter_grade(70, "quiz") == letter_grade(2, "assignment") == "C-"


def test_float_noise_does_not_drop_a_band():
    assert letter_grade(89.99999999, "quiz") == "A-"
    assert letter_grade(2.9999999, "assignment") == "B"


def test_ungraded_score_has_no_letter():
    assert letter_grade(None, "assignment") is None
    assert letter_grade(None, "quiz") is None


def test_invalid_input_raises():
    with pytest.raises(ValueError):
        letter_grade(5, "assignment")
    with pytest.raises(ValueError):
        letter_grade(101, "quiz")
    with pytest.raises(ValueError):
        letter_grade(-1, "quiz")
    with pytest.raises(ValueError):
        letter_grade(80, "essay")


def test_quiz_response_includes_computed_grade(client, users, course, headers_for):
    h = headers_for(users["student"])
    # quiz1 has 2 questions: one right = 50% = F, both right = 100% = A+
    half = client.post(f"/quizzes/{course['quiz1'].id}/submit", json={"answers": [1, 0]}, headers=h).json()
    assert half["score_percent"] == 50.0 and half["grade"] == "F"
    full = client.post(f"/quizzes/{course['quiz1'].id}/submit", json={"answers": [1, 1]}, headers=h).json()
    assert full["grade"] == "A+"


def test_assignment_grade_response_includes_computed_grade(client, users, course, headers_for):
    sub = client.post(f"/assignments/{course['assignment'].id}/submit", headers=headers_for(users["student"]))
    resp = client.post(f"/submissions/{sub.json()['submission_id']}/grade", json={"score": 3},
                       headers=headers_for(users["facilitator"]))
    assert resp.json()["score"] == 3 and resp.json()["grade"] == "B"


def test_grade_is_computed_not_stored():
    assert not hasattr(models.Submission, "grade")
    assert "grade" not in models.Submission.__table__.columns
