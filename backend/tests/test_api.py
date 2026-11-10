"""Tests for the student/facilitator/parent/public API routes in main.py --
auth (signup/login), role enforcement via JWT, gating surfaced as HTTP
errors, and response shapes."""


# ---------- auth ----------

def test_signup_and_login_roundtrip(client, school_row):
    signup = client.post("/auth/signup", json={
        "name": "Abebe", "email": "abebe@test.gobez-demo.com", "password": "longenough", "role": "student",
        "school_id": school_row.id,
    })
    assert signup.status_code == 200
    assert signup.json()["role"] == "student"

    login = client.post("/auth/login", json={"email": "abebe@test.gobez-demo.com", "password": "longenough"})
    assert login.status_code == 200
    assert login.json()["access_token"]


def test_login_wrong_password_rejected(client, school_row):
    client.post("/auth/signup", json={
        "name": "Abebe", "email": "abebe2@test.gobez-demo.com", "password": "longenough", "role": "student",
        "school_id": school_row.id,
    })
    resp = client.post("/auth/login", json={"email": "abebe2@test.gobez-demo.com", "password": "nope"})
    assert resp.status_code == 401


def test_signup_duplicate_email_rejected(client, school_row):
    body = {"name": "A", "email": "dup@test.gobez-demo.com", "password": "longenough", "role": "student", "school_id": school_row.id}
    assert client.post("/auth/signup", json=body).status_code == 200
    assert client.post("/auth/signup", json=body).status_code == 400


def test_signup_short_password_rejected(client, school_row):
    resp = client.post("/auth/signup", json={
        "name": "A", "email": "short@test.gobez-demo.com", "password": "short", "role": "student",
        "school_id": school_row.id,
    })
    assert resp.status_code == 400


def test_signup_as_admin_is_blocked(client):
    resp = client.post("/auth/signup", json={
        "name": "Sneaky", "email": "sneaky@test.gobez-demo.com", "password": "longenough", "role": "admin",
    })
    assert resp.status_code == 400


def test_parent_signup_links_to_child_by_email(client, school_row):
    client.post("/auth/signup", json={
        "name": "Kid", "email": "kid@test.gobez-demo.com", "password": "longenough", "role": "student",
        "school_id": school_row.id,
    })
    resp = client.post("/auth/signup", json={
        "name": "Mom", "email": "mom@test.gobez-demo.com", "password": "longenough", "role": "parent",
        "child_email": "kid@test.gobez-demo.com",
    })
    assert resp.status_code == 200


def test_parent_signup_without_child_email_rejected(client):
    resp = client.post("/auth/signup", json={
        "name": "Mom", "email": "mom2@test.gobez-demo.com", "password": "longenough", "role": "parent",
    })
    assert resp.status_code == 400


def test_whoami_requires_token(client):
    assert client.get("/auth/me").status_code == 401


def test_whoami_returns_caller(client, users, headers_for):
    resp = client.get("/auth/me", headers=headers_for(users["student"]))
    assert resp.status_code == 200
    assert resp.json()["role"] == "student"


def test_whoami_for_facilitator_includes_cohort_ids(client, users, headers_for):
    resp = client.get("/auth/me", headers=headers_for(users["facilitator"]))
    assert resp.status_code == 200
    assert resp.json()["cohort_ids"] == [users["cohort"].id]


# ---------- course browsing (public) ----------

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

def test_submit_quiz_requires_auth(client, course):
    resp = client.post(f"/quizzes/{course['quiz1'].id}/submit", json={"answers": [1, 1]})
    assert resp.status_code == 401


def test_submit_quiz_requires_student_role(client, users, course, headers_for):
    resp = client.post(
        f"/quizzes/{course['quiz1'].id}/submit",
        json={"answers": [1, 1]},
        headers=headers_for(users["facilitator"]),
    )
    assert resp.status_code == 403


def test_submit_quiz_success(client, users, course, headers_for):
    resp = client.post(
        f"/quizzes/{course['quiz1'].id}/submit",
        json={"answers": [1, 1]},
        headers=headers_for(users["student"]),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["score_percent"] == 100.0
    assert body["passed"] is True
    assert body["certificate_issued"] is False


def test_submit_quiz_gate_returns_400(client, users, course, headers_for):
    resp = client.post(
        f"/quizzes/{course['module_exam'].id}/submit",
        json={"answers": [0, 0, 0, 0]},
        headers=headers_for(users["student"]),
    )
    assert resp.status_code == 400


def test_submit_final_exam_issues_certificate_via_api(client, users, course, headers_for):
    student_headers = headers_for(users["student"])
    client.post(f"/quizzes/{course['quiz1'].id}/submit", json={"answers": [1, 1]}, headers=student_headers)
    client.post(f"/quizzes/{course['quiz2'].id}/submit", json={"answers": [1, 1]}, headers=student_headers)
    client.post(f"/quizzes/{course['module_exam'].id}/submit", json={"answers": [0, 0, 0, 0]}, headers=student_headers)

    sub = client.post(f"/assignments/{course['assignment'].id}/submit", headers=student_headers)
    submission_id = sub.json()["submission_id"]
    client.post(f"/submissions/{submission_id}/grade", json={"score": 3},
                headers=headers_for(users["facilitator"]))

    resp = client.post(
        f"/quizzes/{course['final_exam'].id}/submit", json={"answers": [0, 0, 0, 0]}, headers=student_headers,
    )
    body = resp.json()
    assert body["certificate_issued"] is True
    assert body["verification_id"] is not None


# ---------- submit / grade assignment ----------

def test_submit_assignment_requires_student_role(client, users, course, headers_for):
    resp = client.post(f"/assignments/{course['assignment'].id}/submit", headers=headers_for(users["parent"]))
    assert resp.status_code == 403


def test_grade_assignment_requires_facilitator_or_admin(client, users, course, headers_for):
    student_headers = headers_for(users["student"])
    sub = client.post(f"/assignments/{course['assignment'].id}/submit", headers=student_headers)
    submission_id = sub.json()["submission_id"]
    resp = client.post(f"/submissions/{submission_id}/grade", json={"score": 3}, headers=student_headers)
    assert resp.status_code == 403


def test_grade_assignment_rejects_non_owning_facilitator(client, users, course, headers_for):
    sub = client.post(f"/assignments/{course['assignment'].id}/submit", headers=headers_for(users["student"]))
    submission_id = sub.json()["submission_id"]
    resp = client.post(
        f"/submissions/{submission_id}/grade",
        json={"score": 3},
        headers=headers_for(users["other_facilitator"]),
    )
    assert resp.status_code == 400


# ---------- dashboards ----------

def test_student_progress_requires_student_role(client, users, course, headers_for):
    resp = client.get(f"/me/progress/{course['course'].id}", headers=headers_for(users["facilitator"]))
    assert resp.status_code == 403


def test_facilitator_overview_scopes_to_own_cohort(client, users, course, headers_for):
    resp = client.get(f"/facilitator/cohorts/{users['cohort'].id}/overview", headers=headers_for(users["facilitator"]))
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["students"]) == 1
    assert body["students"][0]["student_id"] == users["student"].id


def test_facilitator_cannot_view_other_cohort(client, users, course, headers_for):
    resp = client.get(f"/facilitator/cohorts/{users['cohort'].id}/overview", headers=headers_for(users["other_facilitator"]))
    assert resp.status_code == 403


def test_admin_can_view_any_cohort_overview(client, users, course, headers_for):
    resp = client.get(f"/facilitator/cohorts/{users['cohort'].id}/overview", headers=headers_for(users["admin"]))
    assert resp.status_code == 200


def test_parent_view_requires_parent_role(client, users, course, headers_for):
    resp = client.get("/me/child-progress", headers=headers_for(users["student"]))
    assert resp.status_code == 403


def test_parent_view_excludes_scores(client, users, course, headers_for):
    client.post(f"/quizzes/{course['quiz1'].id}/submit", json={"answers": [1, 1]}, headers=headers_for(users["student"]))
    resp = client.get("/me/child-progress", headers=headers_for(users["parent"]))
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


def test_verify_real_certificate(client, users, course, headers_for):
    student_headers = headers_for(users["student"])
    client.post(f"/quizzes/{course['quiz1'].id}/submit", json={"answers": [1, 1]}, headers=student_headers)
    client.post(f"/quizzes/{course['quiz2'].id}/submit", json={"answers": [1, 1]}, headers=student_headers)
    client.post(f"/quizzes/{course['module_exam'].id}/submit", json={"answers": [0, 0, 0, 0]}, headers=student_headers)
    sub = client.post(f"/assignments/{course['assignment'].id}/submit", headers=student_headers)
    client.post(f"/submissions/{sub.json()['submission_id']}/grade",
                json={"score": 4}, headers=headers_for(users["facilitator"]))
    final = client.post(f"/quizzes/{course['final_exam'].id}/submit", json={"answers": [0, 0, 0, 0]}, headers=student_headers)
    verification_id = final.json()["verification_id"]

    resp = client.get(f"/certificates/verify/{verification_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["valid"] is True
    assert body["student_name"] == users["student"].name


def test_chapter_video_url_is_null_by_default_and_returned_when_set(client, course, db_session):
    cid = course["chapter1"].id
    assert client.get(f"/chapters/{cid}").json()["video_url"] is None
    course["chapter1"].video_url = "https://www.youtube.com/watch?v=O96fE1E-rf8"
    db_session.commit()
    assert client.get(f"/chapters/{cid}").json()["video_url"] == "https://www.youtube.com/watch?v=O96fE1E-rf8"
