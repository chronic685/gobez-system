"""Tests for the admin content-authoring + user/cohort management API
(admin.py) -- role checks via JWT, question validation, duplicate
protection, PATCH edits, user/cohort management, and a full
build-a-course-from-scratch-to-certificate integration test."""


def _admin_headers(users, headers_for):
    return headers_for(users["admin"])


# ---------- role checks ----------

def test_create_course_requires_admin_role(client, users, headers_for):
    resp = client.post(
        "/admin/courses",
        json={"title": "X", "track": "Grade 9-10", "duration_weeks": 1},
        headers=headers_for(users["facilitator"]),
    )
    assert resp.status_code == 403


def test_create_course_requires_auth(client):
    resp = client.post("/admin/courses", json={"title": "X", "track": "Grade 9-10", "duration_weeks": 1})
    assert resp.status_code == 401


def test_create_course_success(client, users, headers_for):
    resp = client.post(
        "/admin/courses",
        json={"title": "Money Basics", "track": "Grade 9-10", "duration_weeks": 1},
        headers=_admin_headers(users, headers_for),
    )
    assert resp.status_code == 200
    assert resp.json()["title"] == "Money Basics"


# ---------- question validation ----------

def test_quiz_rejects_question_with_one_choice(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    course_id = client.post("/admin/courses", json={"title": "C", "track": "Grade 9-10", "duration_weeks": 1}, headers=h).json()["id"]
    module_id = client.post(f"/admin/courses/{course_id}/modules", json={"week_number": 1, "title": "M1"}, headers=h).json()["id"]
    chapter_id = client.post(f"/admin/modules/{module_id}/chapters",
                              json={"order_index": 1, "title": "Ch1", "lesson_content": "..."}, headers=h).json()["id"]

    resp = client.post(f"/admin/chapters/{chapter_id}/quiz", json={
        "questions": [{"text": "bad", "choices": ["only one"], "correct_index": 0}],
    }, headers=h)
    assert resp.status_code == 400


def test_quiz_rejects_correct_index_out_of_range(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    course_id = client.post("/admin/courses", json={"title": "C", "track": "Grade 9-10", "duration_weeks": 1}, headers=h).json()["id"]
    module_id = client.post(f"/admin/courses/{course_id}/modules", json={"week_number": 1, "title": "M1"}, headers=h).json()["id"]
    chapter_id = client.post(f"/admin/modules/{module_id}/chapters",
                              json={"order_index": 1, "title": "Ch1", "lesson_content": "..."}, headers=h).json()["id"]

    resp = client.post(f"/admin/chapters/{chapter_id}/quiz", json={
        "questions": [{"text": "bad", "choices": ["a", "b"], "correct_index": 5}],
    }, headers=h)
    assert resp.status_code == 400


# ---------- duplicate protection ----------

def test_chapter_cannot_have_two_quizzes(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    course_id = client.post("/admin/courses", json={"title": "C", "track": "Grade 9-10", "duration_weeks": 1}, headers=h).json()["id"]
    module_id = client.post(f"/admin/courses/{course_id}/modules", json={"week_number": 1, "title": "M1"}, headers=h).json()["id"]
    chapter_id = client.post(f"/admin/modules/{module_id}/chapters",
                              json={"order_index": 1, "title": "Ch1", "lesson_content": "..."}, headers=h).json()["id"]
    first = client.post(f"/admin/chapters/{chapter_id}/quiz", json={
        "questions": [{"text": "q", "choices": ["a", "b"], "correct_index": 0}],
    }, headers=h)
    assert first.status_code == 200
    second = client.post(f"/admin/chapters/{chapter_id}/quiz", json={
        "questions": [{"text": "q2", "choices": ["a", "b"], "correct_index": 0}],
    }, headers=h)
    assert second.status_code == 400


def test_module_cannot_have_two_exams(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    course_id = client.post("/admin/courses", json={"title": "C", "track": "Grade 9-10", "duration_weeks": 1}, headers=h).json()["id"]
    module_id = client.post(f"/admin/courses/{course_id}/modules", json={"week_number": 1, "title": "M1"}, headers=h).json()["id"]
    first = client.post(f"/admin/modules/{module_id}/exam", json={"questions": []}, headers=h)
    assert first.status_code == 200
    second = client.post(f"/admin/modules/{module_id}/exam", json={"questions": []}, headers=h)
    assert second.status_code == 400


def test_course_cannot_have_two_final_exams(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    course_id = client.post("/admin/courses", json={"title": "C", "track": "Grade 9-10", "duration_weeks": 1}, headers=h).json()["id"]
    first = client.post(f"/admin/courses/{course_id}/final-exam", json={"questions": []}, headers=h)
    assert first.status_code == 200
    second = client.post(f"/admin/courses/{course_id}/final-exam", json={"questions": []}, headers=h)
    assert second.status_code == 400


def test_module_cannot_have_two_assignments(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    course_id = client.post("/admin/courses", json={"title": "C", "track": "Grade 9-10", "duration_weeks": 1}, headers=h).json()["id"]
    module_id = client.post(f"/admin/courses/{course_id}/modules", json={"week_number": 1, "title": "M1"}, headers=h).json()["id"]
    first = client.post(f"/admin/modules/{module_id}/assignment", json={"title": "A", "description": "..."}, headers=h)
    assert first.status_code == 200
    second = client.post(f"/admin/modules/{module_id}/assignment", json={"title": "A2", "description": "..."}, headers=h)
    assert second.status_code == 400


# ---------- PATCH edits ----------

def test_patch_course_updates_only_given_fields(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    course_id = client.post("/admin/courses", json={"title": "Original", "track": "Grade 9-10", "duration_weeks": 1}, headers=h).json()["id"]
    resp = client.patch(f"/admin/courses/{course_id}", json={"title": "Renamed"}, headers=h)
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "Renamed"
    assert body["track"] == "Grade 9-10"  # untouched


def test_patch_quiz_clear_max_retakes(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    course_id = client.post("/admin/courses", json={"title": "C", "track": "Grade 9-10", "duration_weeks": 1}, headers=h).json()["id"]
    quiz_id = client.post(f"/admin/courses/{course_id}/final-exam", json={"max_retakes": 2, "questions": []}, headers=h).json()["id"]

    resp = client.patch(f"/admin/quizzes/{quiz_id}", json={"clear_max_retakes": True}, headers=h)
    assert resp.status_code == 200
    assert resp.json()["max_retakes"] is None


def test_add_questions_grows_bank(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    course_id = client.post("/admin/courses", json={"title": "C", "track": "Grade 9-10", "duration_weeks": 1}, headers=h).json()["id"]
    quiz_id = client.post(f"/admin/courses/{course_id}/final-exam", json={
        "questions": [{"text": "q1", "choices": ["a", "b"], "correct_index": 0}],
    }, headers=h).json()["id"]

    resp = client.post(f"/admin/quizzes/{quiz_id}/questions", json={
        "questions": [{"text": "q2", "choices": ["a", "b"], "correct_index": 1}],
    }, headers=h)
    assert resp.status_code == 200
    assert resp.json()["question_count"] == 2


# ---------- user / cohort management ----------

def test_list_users_requires_admin(client, users, headers_for):
    resp = client.get("/admin/users", headers=headers_for(users["student"]))
    assert resp.status_code == 403


def test_list_users_filters_by_role(client, users, headers_for):
    resp = client.get("/admin/users?role=student", headers=_admin_headers(users, headers_for))
    assert resp.status_code == 200
    body = resp.json()
    assert all(u["role"] == "student" for u in body)
    assert any(u["id"] == users["student"].id for u in body)


def test_create_cohort_requires_real_facilitator(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    resp = client.post("/admin/cohorts", json={"track": "Grade 11-12", "facilitator_id": users["student"].id}, headers=h)
    assert resp.status_code == 400


def test_create_cohort_and_enroll_student(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    cohort_resp = client.post("/admin/cohorts", json={"track": "Grade 11-12", "facilitator_id": users["facilitator"].id}, headers=h)
    assert cohort_resp.status_code == 200
    new_cohort_id = cohort_resp.json()["id"]

    signup = client.post("/auth/signup", json={
        "name": "New Student", "email": "newstudent@test.gobez-demo.com", "password": "longenough", "role": "student",
        "school_id": users["school"].id,
    })
    new_student_id = signup.json()["user_id"]

    enroll = client.post(f"/admin/cohorts/{new_cohort_id}/enroll/{new_student_id}", headers=h)
    assert enroll.status_code == 200
    assert enroll.json() == {"student_id": new_student_id, "cohort_id": new_cohort_id}


def test_enroll_rejects_non_student(client, users, headers_for):
    h = _admin_headers(users, headers_for)
    cohort_id = client.post("/admin/cohorts", json={"track": "Grade 11-12", "facilitator_id": users["facilitator"].id}, headers=h).json()["id"]
    resp = client.post(f"/admin/cohorts/{cohort_id}/enroll/{users['parent'].id}", headers=h)
    assert resp.status_code == 400


# ---------- full integration: build a course from scratch, take it to a certificate ----------

def test_full_course_build_to_certificate(client, users, headers_for):
    admin_headers = _admin_headers(users, headers_for)
    student_headers = headers_for(users["student"])
    facilitator_headers = headers_for(users["facilitator"])

    course_id = client.post("/admin/courses", json={
        "title": "Money Basics", "track": "Grade 9-10", "duration_weeks": 1,
    }, headers=admin_headers).json()["id"]

    module_id = client.post(f"/admin/courses/{course_id}/modules", json={
        "week_number": 1, "title": "Budgeting",
    }, headers=admin_headers).json()["id"]

    chapter_id = client.post(f"/admin/modules/{module_id}/chapters", json={
        "order_index": 1, "title": "Needs vs Wants", "lesson_content": "...",
    }, headers=admin_headers).json()["id"]

    chapter_quiz_id = client.post(f"/admin/chapters/{chapter_id}/quiz", json={
        "questions": [{"text": "A need is...", "choices": ["essential", "optional"], "correct_index": 0}],
    }, headers=admin_headers).json()["id"]

    assignment_id = client.post(f"/admin/modules/{module_id}/assignment", json={
        "title": "Make a budget", "description": "...",
    }, headers=admin_headers).json()["id"]

    module_exam_id = client.post(f"/admin/modules/{module_id}/exam", json={
        "max_retakes": 2,
        "questions": [{"text": "Savings are...", "choices": ["good", "bad"], "correct_index": 0}],
    }, headers=admin_headers).json()["id"]

    final_exam_id = client.post(f"/admin/courses/{course_id}/final-exam", json={
        "max_retakes": 2,
        "questions": [{"text": "Budgeting means...", "choices": ["planning spend", "random spend"], "correct_index": 0}],
    }, headers=admin_headers).json()["id"]

    # This course has a different track than the student's cohort, so
    # route the student through it directly via quiz/assignment ids rather
    # than through facilitator_overview (which matches by cohort track).
    assert client.post(f"/quizzes/{chapter_quiz_id}/submit", json={"answers": [0]},
                        headers=student_headers).json()["passed"] is True

    assert client.post(f"/quizzes/{module_exam_id}/submit", json={"answers": [0]},
                        headers=student_headers).json()["passed"] is True

    sub_id = client.post(f"/assignments/{assignment_id}/submit", headers=student_headers).json()["submission_id"]
    client.post(f"/submissions/{sub_id}/grade", json={"score": 3}, headers=facilitator_headers)

    final = client.post(f"/quizzes/{final_exam_id}/submit", json={"answers": [0]}, headers=student_headers)
    final_body = final.json()
    assert final_body["passed"] is True
    assert final_body["certificate_issued"] is True
    assert final_body["verification_id"] is not None

    verify = client.get(f"/certificates/verify/{final_body['verification_id']}")
    assert verify.status_code == 200
    assert verify.json()["course"] == "Money Basics"
