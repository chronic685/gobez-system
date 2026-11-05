"""Tests for the student/facilitator/parent/public API routes in main.py --
role enforcement, gating surfaced as HTTP errors, and response shapes."""


# ---------- course browsing ----------

def test_get_course_returns_structure(client, course):
    resp = client.get(f"/courses/{course['course'].id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "Test Course"
    assert len(body["modules"]) == 1
    assert body["modules"][0]["module_exam_id"] == course["module_exam"].id
    assert body["final_exam_id"] == course["final_exam"].id


def test_get_course_404(client):
    resp = client.get("/courses/999999")
    assert resp.status_code == 404


def test_get_chapter_includes_quiz_questions(client, course):
    resp = client.get(f"/chapters/{course['chapter1'].id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["quiz"]["id"] == course["quiz1"].id
    assert len(body["quiz"]["questions"]) == 2
    # correct_index must never leak to the client.
    assert "correct_index" not in body["quiz"]["questions"][0]


def test_get_quiz_for_module_exam(client, course):
    resp = client.get(f"/quizzes/{course['module_exam'].id}")
    assert resp.status_code == 200
    assert resp.json()["type"] == "module"


# ---------- submit quiz ----------

def test_submit_quiz_requires_student_role(client, users, course):
    resp = client.post(
        f"/quizzes/{course['quiz1'].id}/submit",
        json={"student_id": users["facilitator"].id, "answers": [1, 1]},
    )
    assert resp.status_code == 403


def test_submit_quiz_success(client, users, course):
    resp = client.post(
        f"/quizzes/{course['quiz1'].id}/submit",
        json={"student_id": users["student"].id, "answers": [1, 1]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["score_percent"] == 100.0
    assert body["passed"] is True
    assert body["certificate_issued"] is False


def test_submit_quiz_gate_returns_400(client, users, course):
    resp = client.post(
        f"/quizzes/{course['module_exam'].id}/submit",
        json={"student_id": users["student"].id, "answers": [0, 0, 0, 0]},
    )
    assert resp.status_code == 400


def test_submit_final_exam_issues_certificate_via_api(client, users, course):
    student_id = users["student"].id
    client.post(f"/quizzes/{course['quiz1'].id}/submit", json={"student_id": student_id, "answers": [1, 1]})
    client.post(f"/quizzes/{course['quiz2'].id}/submit", json={"student_id": student_id, "answers": [1, 1]})
    client.post(f"/quizzes/{course['module_exam'].id}/submit", json={"student_id": student_id, "answers": [0, 0, 0, 0]})

    sub = client.post(f"/assignments/{course['assignment'].id}/submit", json={"student_id": student_id})
    submission_id = sub.json()["submission_id"]
    client.post(f"/submissions/{submission_id}/grade", json={"facilitator_id": users["facilitator"].id, "score": 3})

    resp = client.post(
        f"/quizzes/{course['final_exam'].id}/submit",
        json={"student_id": student_id, "answers": [0, 0, 0, 0]},
    )
    body = resp.json()
    assert body["certificate_issued"] is True
    assert body["verification_id"] is not None


# ---------- submit / grade assignment ----------

def test_submit_assignment_requires_student_role(client, users, course):
    resp = client.post(f"/assignments/{course['assignment'].id}/submit", json={"student_id": users["parent"].id})
    assert resp.status_code == 403


def test_grade_assignment_requires_facilitator_or_admin(client, users, course):
    student_id = users["student"].id
    sub = client.post(f"/assignments/{course['assignment'].id}/submit", json={"student_id": student_id})
    submission_id = sub.json()["submission_id"]
    resp = client.post(f"/submissions/{submission_id}/grade", json={"facilitator_id": student_id, "score": 3})
    assert resp.status_code == 403


def test_grade_assignment_rejects_non_owning_facilitator(client, users, course):
    student_id = users["student"].id
    sub = client.post(f"/assignments/{course['assignment'].id}/submit", json={"student_id": student_id})
    submission_id = sub.json()["submission_id"]
    resp = client.post(
        f"/submissions/{submission_id}/grade",
        json={"facilitator_id": users["other_facilitator"].id, "score": 3},
    )
    assert resp.status_code == 400


# ---------- dashboards ----------

def test_student_progress_requires_student_role(client, users, course):
    resp = client.get(f"/students/{users['facilitator'].id}/courses/{course['course'].id}/progress")
    assert resp.status_code == 403


def test_facilitator_overview_scopes_to_own_cohort(client, users, course):
    resp = client.get(f"/facilitator/{users['facilitator'].id}/cohorts/{users['cohort'].id}/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["students"]) == 1
    assert body["students"][0]["student_id"] == users["student"].id


def test_facilitator_cannot_view_other_cohort(client, users, course):
    resp = client.get(f"/facilitator/{users['other_facilitator'].id}/cohorts/{users['cohort'].id}/overview")
    assert resp.status_code == 403


def test_admin_can_view_any_cohort_overview(client, users, course):
    resp = client.get(f"/facilitator/{users['admin'].id}/cohorts/{users['cohort'].id}/overview")
    assert resp.status_code == 200


def test_parent_view_requires_parent_role(client, users, course):
    resp = client.get(f"/parents/{users['student'].id}/child-progress")
    assert resp.status_code == 403


def test_parent_view_excludes_scores(client, users, course):
    client.post(
        f"/quizzes/{course['quiz1'].id}/submit",
        json={"student_id": users["student"].id, "answers": [1, 1]},
    )
    resp = client.get(f"/parents/{users['parent'].id}/child-progress")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {
        "child_name", "course", "modules_completed", "modules_total", "certificate_issued",
    }
    assert body["child_name"] == users["student"].name
    assert body["certificate_issued"] is False


# ---------- certificate verification ----------

def test_verify_unknown_certificate_404(client):
    resp = client.get("/certificates/verify/DOESNOTEXIST")
    assert resp.status_code == 404


def test_verify_real_certificate(client, users, course):
    student_id = users["student"].id
    client.post(f"/quizzes/{course['quiz1'].id}/submit", json={"student_id": student_id, "answers": [1, 1]})
    client.post(f"/quizzes/{course['quiz2'].id}/submit", json={"student_id": student_id, "answers": [1, 1]})
    client.post(f"/quizzes/{course['module_exam'].id}/submit", json={"student_id": student_id, "answers": [0, 0, 0, 0]})
    sub = client.post(f"/assignments/{course['assignment'].id}/submit", json={"student_id": student_id})
    client.post(f"/submissions/{sub.json()['submission_id']}/grade",
                json={"facilitator_id": users["facilitator"].id, "score": 4})
    final = client.post(f"/quizzes/{course['final_exam'].id}/submit",
                         json={"student_id": student_id, "answers": [0, 0, 0, 0]})
    verification_id = final.json()["verification_id"]

    resp = client.get(f"/certificates/verify/{verification_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["valid"] is True
    assert body["student_name"] == users["student"].name
