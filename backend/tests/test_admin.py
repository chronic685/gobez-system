"""Tests for the admin content-authoring API (admin.py) -- role checks,
question validation, duplicate protection, PATCH edits, and a full
build-a-course-from-scratch-to-certificate integration test."""


def _admin_id(users):
    return users["admin"].id


# ---------- role checks ----------

def test_create_course_requires_admin_role(client, users):
    resp = client.post(
        "/admin/courses",
        json={"admin_id": users["facilitator"].id, "title": "X", "track": "Grade 9-10", "duration_weeks": 1},
    )
    assert resp.status_code == 403


def test_create_course_unknown_admin_404(client):
    resp = client.post(
        "/admin/courses",
        json={"admin_id": 999999, "title": "X", "track": "Grade 9-10", "duration_weeks": 1},
    )
    assert resp.status_code == 404


def test_create_course_success(client, users):
    resp = client.post(
        "/admin/courses",
        json={"admin_id": _admin_id(users), "title": "Money Basics", "track": "Grade 9-10", "duration_weeks": 1},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "Money Basics"


# ---------- question validation ----------

def test_quiz_rejects_question_with_one_choice(client, users):
    course_resp = client.post("/admin/courses", json={
        "admin_id": _admin_id(users), "title": "C", "track": "Grade 9-10", "duration_weeks": 1,
    })
    course_id = course_resp.json()["id"]
    module_resp = client.post(f"/admin/courses/{course_id}/modules", json={
        "admin_id": _admin_id(users), "week_number": 1, "title": "M1",
    })
    module_id = module_resp.json()["id"]
    chapter_resp = client.post(f"/admin/modules/{module_id}/chapters", json={
        "admin_id": _admin_id(users), "order_index": 1, "title": "Ch1", "lesson_content": "...",
    })
    chapter_id = chapter_resp.json()["id"]

    resp = client.post(f"/admin/chapters/{chapter_id}/quiz", json={
        "admin_id": _admin_id(users),
        "questions": [{"text": "bad", "choices": ["only one"], "correct_index": 0}],
    })
    assert resp.status_code == 400


def test_quiz_rejects_correct_index_out_of_range(client, users):
    course_id = client.post("/admin/courses", json={
        "admin_id": _admin_id(users), "title": "C", "track": "Grade 9-10", "duration_weeks": 1,
    }).json()["id"]
    module_id = client.post(f"/admin/courses/{course_id}/modules", json={
        "admin_id": _admin_id(users), "week_number": 1, "title": "M1",
    }).json()["id"]
    chapter_id = client.post(f"/admin/modules/{module_id}/chapters", json={
        "admin_id": _admin_id(users), "order_index": 1, "title": "Ch1", "lesson_content": "...",
    }).json()["id"]

    resp = client.post(f"/admin/chapters/{chapter_id}/quiz", json={
        "admin_id": _admin_id(users),
        "questions": [{"text": "bad", "choices": ["a", "b"], "correct_index": 5}],
    })
    assert resp.status_code == 400


# ---------- duplicate protection ----------

def test_chapter_cannot_have_two_quizzes(client, users):
    course_id = client.post("/admin/courses", json={
        "admin_id": _admin_id(users), "title": "C", "track": "Grade 9-10", "duration_weeks": 1,
    }).json()["id"]
    module_id = client.post(f"/admin/courses/{course_id}/modules", json={
        "admin_id": _admin_id(users), "week_number": 1, "title": "M1",
    }).json()["id"]
    chapter_id = client.post(f"/admin/modules/{module_id}/chapters", json={
        "admin_id": _admin_id(users), "order_index": 1, "title": "Ch1", "lesson_content": "...",
    }).json()["id"]
    first = client.post(f"/admin/chapters/{chapter_id}/quiz", json={
        "admin_id": _admin_id(users),
        "questions": [{"text": "q", "choices": ["a", "b"], "correct_index": 0}],
    })
    assert first.status_code == 200
    second = client.post(f"/admin/chapters/{chapter_id}/quiz", json={
        "admin_id": _admin_id(users),
        "questions": [{"text": "q2", "choices": ["a", "b"], "correct_index": 0}],
    })
    assert second.status_code == 400


def test_module_cannot_have_two_exams(client, users):
    course_id = client.post("/admin/courses", json={
        "admin_id": _admin_id(users), "title": "C", "track": "Grade 9-10", "duration_weeks": 1,
    }).json()["id"]
    module_id = client.post(f"/admin/courses/{course_id}/modules", json={
        "admin_id": _admin_id(users), "week_number": 1, "title": "M1",
    }).json()["id"]
    first = client.post(f"/admin/modules/{module_id}/exam", json={"admin_id": _admin_id(users), "questions": []})
    assert first.status_code == 200
    second = client.post(f"/admin/modules/{module_id}/exam", json={"admin_id": _admin_id(users), "questions": []})
    assert second.status_code == 400


def test_course_cannot_have_two_final_exams(client, users):
    course_id = client.post("/admin/courses", json={
        "admin_id": _admin_id(users), "title": "C", "track": "Grade 9-10", "duration_weeks": 1,
    }).json()["id"]
    first = client.post(f"/admin/courses/{course_id}/final-exam", json={"admin_id": _admin_id(users), "questions": []})
    assert first.status_code == 200
    second = client.post(f"/admin/courses/{course_id}/final-exam", json={"admin_id": _admin_id(users), "questions": []})
    assert second.status_code == 400


def test_module_cannot_have_two_assignments(client, users):
    course_id = client.post("/admin/courses", json={
        "admin_id": _admin_id(users), "title": "C", "track": "Grade 9-10", "duration_weeks": 1,
    }).json()["id"]
    module_id = client.post(f"/admin/courses/{course_id}/modules", json={
        "admin_id": _admin_id(users), "week_number": 1, "title": "M1",
    }).json()["id"]
    first = client.post(f"/admin/modules/{module_id}/assignment", json={
        "admin_id": _admin_id(users), "title": "A", "description": "...",
    })
    assert first.status_code == 200
    second = client.post(f"/admin/modules/{module_id}/assignment", json={
        "admin_id": _admin_id(users), "title": "A2", "description": "...",
    })
    assert second.status_code == 400


# ---------- PATCH edits ----------

def test_patch_course_updates_only_given_fields(client, users):
    course_id = client.post("/admin/courses", json={
        "admin_id": _admin_id(users), "title": "Original", "track": "Grade 9-10", "duration_weeks": 1,
    }).json()["id"]
    resp = client.patch(f"/admin/courses/{course_id}", json={"admin_id": _admin_id(users), "title": "Renamed"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "Renamed"
    assert body["track"] == "Grade 9-10"  # untouched


def test_patch_quiz_clear_max_retakes(client, users):
    course_id = client.post("/admin/courses", json={
        "admin_id": _admin_id(users), "title": "C", "track": "Grade 9-10", "duration_weeks": 1,
    }).json()["id"]
    quiz_id = client.post(f"/admin/courses/{course_id}/final-exam", json={
        "admin_id": _admin_id(users), "max_retakes": 2, "questions": [],
    }).json()["id"]

    resp = client.patch(f"/admin/quizzes/{quiz_id}", json={"admin_id": _admin_id(users), "clear_max_retakes": True})
    assert resp.status_code == 200
    assert resp.json()["max_retakes"] is None


def test_add_questions_grows_bank(client, users):
    course_id = client.post("/admin/courses", json={
        "admin_id": _admin_id(users), "title": "C", "track": "Grade 9-10", "duration_weeks": 1,
    }).json()["id"]
    quiz_id = client.post(f"/admin/courses/{course_id}/final-exam", json={
        "admin_id": _admin_id(users),
        "questions": [{"text": "q1", "choices": ["a", "b"], "correct_index": 0}],
    }).json()["id"]

    resp = client.post(f"/admin/quizzes/{quiz_id}/questions", json={
        "admin_id": _admin_id(users),
        "questions": [{"text": "q2", "choices": ["a", "b"], "correct_index": 1}],
    })
    assert resp.status_code == 200
    assert resp.json()["question_count"] == 2


# ---------- full integration: build a course from scratch, take it to a certificate ----------

def test_full_course_build_to_certificate(client, users):
    admin_id = _admin_id(users)
    student_id = users["student"].id
    facilitator_id = users["facilitator"].id

    course_id = client.post("/admin/courses", json={
        "admin_id": admin_id, "title": "Money Basics", "track": "Grade 9-10", "duration_weeks": 1,
    }).json()["id"]

    module_id = client.post(f"/admin/courses/{course_id}/modules", json={
        "admin_id": admin_id, "week_number": 1, "title": "Budgeting",
    }).json()["id"]

    chapter_id = client.post(f"/admin/modules/{module_id}/chapters", json={
        "admin_id": admin_id, "order_index": 1, "title": "Needs vs Wants", "lesson_content": "...",
    }).json()["id"]

    chapter_quiz_id = client.post(f"/admin/chapters/{chapter_id}/quiz", json={
        "admin_id": admin_id,
        "questions": [{"text": "A need is...", "choices": ["essential", "optional"], "correct_index": 0}],
    }).json()["id"]

    assignment_id = client.post(f"/admin/modules/{module_id}/assignment", json={
        "admin_id": admin_id, "title": "Make a budget", "description": "...",
    }).json()["id"]

    module_exam_id = client.post(f"/admin/modules/{module_id}/exam", json={
        "admin_id": admin_id, "max_retakes": 2,
        "questions": [{"text": "Savings are...", "choices": ["good", "bad"], "correct_index": 0}],
    }).json()["id"]

    final_exam_id = client.post(f"/admin/courses/{course_id}/final-exam", json={
        "admin_id": admin_id, "max_retakes": 2,
        "questions": [{"text": "Budgeting means...", "choices": ["planning spend", "random spend"], "correct_index": 0}],
    }).json()["id"]

    # This course has a different track than the student's cohort, so
    # route the student through it directly via quiz/assignment ids rather
    # than through facilitator_overview (which matches by cohort track).
    assert client.post(f"/quizzes/{chapter_quiz_id}/submit",
                        json={"student_id": student_id, "answers": [0]}).json()["passed"] is True

    assert client.post(f"/quizzes/{module_exam_id}/submit",
                        json={"student_id": student_id, "answers": [0]}).json()["passed"] is True

    sub_id = client.post(f"/assignments/{assignment_id}/submit",
                          json={"student_id": student_id}).json()["submission_id"]
    client.post(f"/submissions/{sub_id}/grade", json={"facilitator_id": facilitator_id, "score": 3})

    final = client.post(f"/quizzes/{final_exam_id}/submit", json={"student_id": student_id, "answers": [0]})
    final_body = final.json()
    assert final_body["passed"] is True
    assert final_body["certificate_issued"] is True
    assert final_body["verification_id"] is not None

    verify = client.get(f"/certificates/verify/{final_body['verification_id']}")
    assert verify.status_code == 200
    assert verify.json()["course"] == "Money Basics"
