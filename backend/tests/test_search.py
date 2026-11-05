"""GET /admin/search and GET /school-admin/search: matching rules, role
gating, and -- the important one -- that a school_admin never sees another
school's users."""


def _ids(rows):
    return {r["id"] for r in rows}


# ---------- platform admin ----------

def test_admin_search_requires_admin_role(client, users, headers_for):
    for who in ("student", "facilitator", "parent", "school_admin"):
        assert client.get("/admin/search?q=test", headers=headers_for(users[who])).status_code == 403
    assert client.get("/admin/search?q=test").status_code == 401


def test_admin_search_matches_name_case_insensitively_and_partially(client, users, headers_for):
    h = headers_for(users["admin"])
    body = client.get("/admin/search?q=TEST stu", headers=h).json()
    assert users["student"].id in _ids(body["users"])
    assert users["student_b"].id not in _ids(body["users"])  # "Student B" doesn't contain "test stu"


def test_admin_search_matches_email(client, users, headers_for):
    h = headers_for(users["admin"])
    body = client.get("/admin/search?q=facilitator-b@test", headers=h).json()
    assert _ids(body["users"]) == {users["facilitator_b"].id}


def test_admin_search_sees_every_school(client, users, headers_for):
    h = headers_for(users["admin"])
    ids = _ids(client.get("/admin/search?q=student", headers=h).json()["users"])
    assert {users["student"].id, users["student_b"].id} <= ids


def test_admin_search_finds_courses_by_title(client, users, course, headers_for):
    h = headers_for(users["admin"])
    body = client.get("/admin/search?q=tEsT cOuR", headers=h).json()
    assert [c["title"] for c in body["courses"]] == ["Test Course"]
    assert client.get("/admin/search?q=zzzznomatch", headers=h).json() == {"users": [], "courses": []}


def test_search_result_shape(client, users, course, headers_for):
    body = client.get("/admin/search?q=test", headers=headers_for(users["admin"])).json()
    assert set(body) == {"users", "courses"}
    assert {"id", "name", "email", "role", "school_id", "cohort_id"} <= set(body["users"][0])
    assert "hashed_password" not in body["users"][0]
    assert {"id", "title", "track", "duration_weeks"} <= set(body["courses"][0])


def test_wildcard_characters_are_literal(client, users, headers_for):
    h = headers_for(users["admin"])
    # "%" and "_" must not act as SQL wildcards: nothing contains a literal "%".
    assert client.get("/admin/search?q=%25", headers=h).json()["users"] == []
    assert client.get("/admin/search?q=_", headers=h).json()["users"] == []


def test_blank_or_missing_query(client, users, headers_for):
    h = headers_for(users["admin"])
    assert client.get("/admin/search?q=%20%20", headers=h).json() == {"users": [], "courses": []}
    assert client.get("/admin/search?q=", headers=h).status_code == 422
    assert client.get("/admin/search", headers=h).status_code == 422


# ---------- school_admin: scoping ----------

def test_school_admin_search_requires_school_admin_role(client, users, headers_for):
    for who in ("student", "facilitator", "parent", "admin"):
        assert client.get("/school-admin/search?q=test", headers=headers_for(users[who])).status_code == 403
    assert client.get("/school-admin/search?q=test").status_code == 401


def test_school_admin_never_sees_other_schools_users(client, users, headers_for):
    h = headers_for(users["school_admin"])
    # "student" matches both schools' students by name and email...
    body = client.get("/school-admin/search?q=student", headers=h).json()
    assert users["student"].id in _ids(body["users"])
    assert users["student_b"].id not in _ids(body["users"])
    # ...and every possible match is scoped, including a query that matches everyone.
    everyone = client.get("/school-admin/search?q=gobez-demo.com", headers=h).json()["users"]
    assert everyone and all(u["school_id"] == users["school"].id for u in everyone)
    other_school_ids = {users[k].id for k in ("school_admin_b", "facilitator_b", "student_b")}
    assert not (_ids(everyone) & other_school_ids)


def test_school_admin_cannot_find_other_school_user_by_exact_email_or_name(client, users, headers_for):
    h = headers_for(users["school_admin"])
    assert client.get("/school-admin/search?q=student-b@test.gobez-demo.com", headers=h).json()["users"] == []
    assert client.get("/school-admin/search?q=Facilitator B", headers=h).json()["users"] == []


def test_each_school_admin_sees_only_their_own(client, users, headers_for):
    body = client.get("/school-admin/search?q=student", headers=headers_for(users["school_admin_b"])).json()
    assert _ids(body["users"]) == {users["student_b"].id}


def test_school_admin_search_excludes_platform_admin_and_parents(client, users, headers_for):
    h = headers_for(users["school_admin"])
    ids = _ids(client.get("/school-admin/search?q=test", headers=h).json()["users"])
    assert users["admin"].id not in ids and users["parent"].id not in ids


def test_school_admin_search_finds_courses(client, users, course, headers_for):
    body = client.get("/school-admin/search?q=test course", headers=headers_for(users["school_admin"])).json()
    assert [c["title"] for c in body["courses"]] == ["Test Course"]


def test_school_admin_without_school_is_refused(client, db_session, users, headers_for):
    users["school_admin"].school_id = None
    db_session.commit()
    assert client.get("/school-admin/search?q=test", headers=headers_for(users["school_admin"])).status_code == 403
