"""Tests for multi-school support: the School model, school_id on signup,
platform-admin school management, school_admin scoping (own school only),
and the facilitator_overview permission for school_admin."""
import models


def _signup(client, role, school_id, email="new@test.gobez-demo.com"):
    body = {"name": "New", "email": email, "password": "longenough", "role": role}
    if school_id is not _MISSING:
        body["school_id"] = school_id
    return client.post("/auth/signup", json=body)


_MISSING = object()


# ---------- model ----------

def test_school_model_and_user_school_id(db_session, users):
    assert users["school"].name == "Test School"
    assert users["school"].contact_email == "office@test.gobez-demo.com"
    assert users["school_b"].contact_email is None  # nullable
    assert users["student"].school_id == users["school"].id
    assert users["cohort"].school_id == users["school"].id
    # platform admin and parent carry no school
    assert users["admin"].school_id is None
    assert users["parent"].school_id is None


# ---------- public GET /schools ----------

def test_public_schools_list_needs_no_auth_and_hides_contact(client, users):
    resp = client.get("/schools")
    assert resp.status_code == 200
    body = resp.json()
    assert {s["name"] for s in body} == {"Test School", "Other School"}
    assert all(set(s.keys()) == {"id", "name"} for s in body)


# ---------- signup + school_id ----------

def test_student_signup_requires_school_id(client, school_row):
    assert _signup(client, "student", _MISSING).status_code == 400


def test_facilitator_signup_requires_school_id(client, school_row):
    assert _signup(client, "facilitator", _MISSING).status_code == 400


def test_signup_rejects_unknown_school_id(client, school_row):
    assert _signup(client, "student", 99999).status_code == 400
    assert _signup(client, "facilitator", 99999, email="f@test.gobez-demo.com").status_code == 400


def test_signup_with_valid_school_saves_school_id(client, db_session, school_row):
    for role, email in (("student", "s@test.gobez-demo.com"), ("facilitator", "f@test.gobez-demo.com")):
        resp = _signup(client, role, school_row.id, email=email)
        assert resp.status_code == 200
        assert db_session.get(models.User, resp.json()["user_id"]).school_id == school_row.id


def test_parent_signup_needs_no_school_and_stays_null(client, db_session, school_row):
    _signup(client, "student", school_row.id, email="kid@test.gobez-demo.com")
    resp = client.post("/auth/signup", json={
        "name": "Mom", "email": "mom@test.gobez-demo.com", "password": "longenough", "role": "parent",
        "child_email": "kid@test.gobez-demo.com", "school_id": school_row.id,
    })
    assert resp.status_code == 200
    assert db_session.get(models.User, resp.json()["user_id"]).school_id is None


def test_school_admin_and_admin_self_signup_blocked(client, school_row):
    for role in ("school_admin", "admin"):
        assert _signup(client, role, school_row.id, email=f"{role}@test.gobez-demo.com").status_code == 400


# ---------- platform admin: schools ----------

def test_admin_creates_and_lists_schools(client, users, headers_for):
    h = headers_for(users["admin"])
    created = client.post("/admin/schools", json={"name": "Brand New", "contact_email": "x@y.org"}, headers=h)
    assert created.status_code == 200
    assert created.json()["name"] == "Brand New"
    listed = client.get("/admin/schools", headers=h).json()
    assert "Brand New" in {s["name"] for s in listed}


def test_create_school_contact_email_optional_and_name_required(client, users, headers_for):
    h = headers_for(users["admin"])
    assert client.post("/admin/schools", json={"name": "No Email"}, headers=h).status_code == 200
    assert client.post("/admin/schools", json={"name": "   "}, headers=h).status_code == 400


def test_school_endpoints_are_platform_admin_only(client, users, headers_for):
    for who in ("student", "facilitator", "school_admin"):
        h = headers_for(users[who])
        assert client.post("/admin/schools", json={"name": "Nope"}, headers=h).status_code == 403
        assert client.get("/admin/schools", headers=h).status_code == 403
        assert client.post(
            f"/admin/schools/{users['school'].id}/school-admins",
            json={"name": "N", "email": "n@test.gobez-demo.com", "password": "longenough"}, headers=h,
        ).status_code == 403
    assert client.get("/admin/schools").status_code == 401


def test_admin_creates_school_admin_who_can_log_in(client, db_session, users, headers_for):
    h = headers_for(users["admin"])
    resp = client.post(
        f"/admin/schools/{users['school_b'].id}/school-admins",
        json={"name": "Newly Made", "email": "made@test.gobez-demo.com", "password": "longenough"}, headers=h,
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "school_admin"
    assert resp.json()["school_id"] == users["school_b"].id
    login = client.post("/auth/login", json={"email": "made@test.gobez-demo.com", "password": "longenough"})
    assert login.status_code == 200
    assert login.json()["role"] == "school_admin"


def test_create_school_admin_validation(client, users, headers_for):
    h = headers_for(users["admin"])
    ok = {"name": "N", "email": "n@test.gobez-demo.com", "password": "longenough"}
    assert client.post("/admin/schools/99999/school-admins", json=ok, headers=h).status_code == 404
    assert client.post(f"/admin/schools/{users['school'].id}/school-admins",
                       json={**ok, "password": "short"}, headers=h).status_code == 400
    # email already used by an existing account
    assert client.post(f"/admin/schools/{users['school'].id}/school-admins",
                       json={**ok, "email": users["student"].email}, headers=h).status_code == 400


# ---------- cohort <-> school rules (platform admin) ----------

def test_admin_cohort_takes_facilitators_school(client, users, headers_for):
    h = headers_for(users["admin"])
    resp = client.post("/admin/cohorts", json={"track": "G", "facilitator_id": users["facilitator_b"].id}, headers=h)
    assert resp.status_code == 200
    assert resp.json()["school_id"] == users["school_b"].id


def test_admin_cohort_school_mismatch_rejected(client, users, headers_for):
    h = headers_for(users["admin"])
    resp = client.post("/admin/cohorts", json={
        "track": "G", "facilitator_id": users["facilitator"].id, "school_id": users["school_b"].id,
    }, headers=h)
    assert resp.status_code == 400


def test_admin_cohort_facilitator_without_school_rejected(client, db_session, users, headers_for):
    users["facilitator"].school_id = None
    db_session.commit()
    resp = client.post("/admin/cohorts", json={"track": "G", "facilitator_id": users["facilitator"].id},
                       headers=headers_for(users["admin"]))
    assert resp.status_code == 400


def test_admin_enroll_across_schools_rejected(client, users, headers_for):
    h = headers_for(users["admin"])
    resp = client.post(f"/admin/cohorts/{users['cohort'].id}/enroll/{users['student_b'].id}", headers=h)
    assert resp.status_code == 400


def test_platform_admin_unrestricted_across_schools(client, users, headers_for):
    h = headers_for(users["admin"])
    ids = {u["id"] for u in client.get("/admin/users", headers=h).json()}
    assert {users["student"].id, users["student_b"].id} <= ids
    assert client.get(f"/facilitator/cohorts/{users['cohort'].id}/overview", headers=h).status_code != 403
    assert client.get(f"/facilitator/cohorts/{users['cohort_b'].id}/overview", headers=h).status_code != 403


# ---------- school_admin: scoped endpoints ----------

def test_school_admin_endpoints_require_school_admin_role(client, users, headers_for):
    for who in ("student", "facilitator", "parent", "admin"):
        h = headers_for(users[who])
        assert client.get("/school-admin/users", headers=h).status_code == 403
        assert client.post("/school-admin/cohorts", json={"track": "G", "facilitator_id": 1}, headers=h).status_code == 403
    assert client.get("/school-admin/users").status_code == 401


def test_school_admin_lists_only_own_school_users(client, users, headers_for):
    h = headers_for(users["school_admin"])
    body = client.get("/school-admin/users", headers=h).json()
    ids = {u["id"] for u in body}
    assert users["student"].id in ids and users["facilitator"].id in ids
    assert users["student_b"].id not in ids and users["facilitator_b"].id not in ids
    assert users["admin"].id not in ids and users["parent"].id not in ids
    assert all(u["school_id"] == users["school"].id for u in body)


def test_school_admin_user_list_role_filter(client, users, headers_for):
    h = headers_for(users["school_admin"])
    body = client.get("/school-admin/users?role=student", headers=h).json()
    assert body and all(u["role"] == "student" for u in body)
    assert users["student_b"].id not in {u["id"] for u in body}


def test_other_school_admin_sees_only_their_school(client, users, headers_for):
    body = client.get("/school-admin/users", headers=headers_for(users["school_admin_b"])).json()
    ids = {u["id"] for u in body}
    assert users["student_b"].id in ids
    assert users["student"].id not in ids


def test_school_admin_creates_cohort_with_own_facilitator(client, users, headers_for):
    h = headers_for(users["school_admin"])
    resp = client.post("/school-admin/cohorts", json={"track": "Grade 11-12", "facilitator_id": users["facilitator"].id}, headers=h)
    assert resp.status_code == 200
    assert resp.json()["school_id"] == users["school"].id
    cohorts = client.get("/school-admin/cohorts", headers=h).json()
    assert resp.json()["id"] in {c["id"] for c in cohorts}
    assert users["cohort_b"].id not in {c["id"] for c in cohorts}


def test_school_admin_cannot_use_other_schools_facilitator(client, users, headers_for):
    h = headers_for(users["school_admin"])
    resp = client.post("/school-admin/cohorts", json={"track": "G", "facilitator_id": users["facilitator_b"].id}, headers=h)
    assert resp.status_code == 400


def test_school_admin_cohort_rejects_non_facilitator(client, users, headers_for):
    h = headers_for(users["school_admin"])
    assert client.post("/school-admin/cohorts", json={"track": "G", "facilitator_id": users["student"].id}, headers=h).status_code == 400


def test_school_admin_enrolls_own_student_in_own_cohort(client, db_session, users, headers_for):
    h = headers_for(users["school_admin"])
    new_cohort = client.post("/school-admin/cohorts", json={"track": "G", "facilitator_id": users["facilitator"].id}, headers=h).json()["id"]
    resp = client.post(f"/school-admin/cohorts/{new_cohort}/enroll/{users['student'].id}", headers=h)
    assert resp.status_code == 200
    db_session.refresh(users["student"])
    assert users["student"].cohort_id == new_cohort


def test_school_admin_cannot_enroll_other_schools_student(client, db_session, users, headers_for):
    h = headers_for(users["school_admin"])
    resp = client.post(f"/school-admin/cohorts/{users['cohort'].id}/enroll/{users['student_b'].id}", headers=h)
    assert resp.status_code == 400
    db_session.refresh(users["student_b"])
    assert users["student_b"].cohort_id is None


def test_school_admin_cannot_enroll_into_other_schools_cohort(client, db_session, users, headers_for):
    h = headers_for(users["school_admin"])
    resp = client.post(f"/school-admin/cohorts/{users['cohort_b'].id}/enroll/{users['student'].id}", headers=h)
    assert resp.status_code == 403
    db_session.refresh(users["student"])
    assert users["student"].cohort_id == users["cohort"].id  # unchanged
    # a cohort that truly doesn't exist is still 404
    assert client.post(f"/school-admin/cohorts/99999/enroll/{users['student'].id}", headers=h).status_code == 404


def test_school_admin_enroll_rejects_non_student(client, users, headers_for):
    h = headers_for(users["school_admin"])
    resp = client.post(f"/school-admin/cohorts/{users['cohort'].id}/enroll/{users['facilitator'].id}", headers=h)
    assert resp.status_code == 400


def test_school_admin_without_school_is_refused(client, db_session, users, headers_for):
    users["school_admin"].school_id = None
    db_session.commit()
    assert client.get("/school-admin/users", headers=headers_for(users["school_admin"])).status_code == 403


# ---------- facilitator_overview permission ----------

def test_school_admin_can_view_own_schools_cohort_overview(client, course, users, headers_for):
    h = headers_for(users["school_admin"])
    assert client.get(f"/facilitator/cohorts/{users['cohort'].id}/overview", headers=h).status_code == 200
    # a cohort they don't personally "lead" but that is in their school
    assert client.get(f"/facilitator/cohorts/{users['other_cohort'].id}/overview", headers=h).status_code == 200


def test_school_admin_cannot_view_other_schools_cohort_overview(client, course, users, headers_for):
    h = headers_for(users["school_admin"])
    assert client.get(f"/facilitator/cohorts/{users['cohort_b'].id}/overview", headers=h).status_code == 403


def test_facilitator_overview_still_blocks_other_roles_and_other_cohorts(client, course, users, headers_for):
    assert client.get(f"/facilitator/cohorts/{users['cohort'].id}/overview", headers=headers_for(users["student"])).status_code == 403
    assert client.get(f"/facilitator/cohorts/{users['other_cohort'].id}/overview", headers=headers_for(users["facilitator"])).status_code == 403
    assert client.get(f"/facilitator/cohorts/{users['cohort'].id}/overview", headers=headers_for(users["facilitator"])).status_code == 200


def test_me_includes_school_id(client, users, headers_for):
    resp = client.get("/auth/me", headers=headers_for(users["school_admin"]))
    assert resp.json()["school_id"] == users["school"].id
    assert resp.json()["role"] == "school_admin"
