"""Shared test fixtures.

Every test runs against its own in-memory SQLite database, never the real
gobez.db a developer might have seeded locally -- so running `pytest` can
never corrupt or depend on real course data. Each test gets completely
fresh tables (create_all before, drop_all after), so tests never see
leftover data from a previous test.

Since main.py now requires a real JWT for anything acting as a user, the
`headers_for` fixture mints one directly with auth.create_access_token --
the same function the real /auth/login route uses -- so HTTP tests can
send Authorization: Bearer <token> without going through signup/login
every time. A handful of tests do exercise /auth/signup and /auth/login
themselves, to cover that flow specifically.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import database  # noqa: E402
import models  # noqa: E402
from auth import create_access_token, hash_password  # noqa: E402

TEST_ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)

DEMO_PASSWORD = "password123"


@pytest.fixture(autouse=True)
def _rate_limiting_off_by_default():
    """The suite logs in and signs up far more than 10 times a minute from one
    (fake) address, so the limiter is off unless a test asks for it with the
    `rate_limiting_on` fixture."""
    import security
    security.limiter.enabled = False
    yield
    security.limiter.enabled = True
    security.limiter.reset()


@pytest.fixture()
def rate_limiting_on():
    import security
    security.limiter.reset()
    security.limiter.enabled = True
    yield security
    security.limiter.reset()


@pytest.fixture()
def db_session():
    database.Base.metadata.create_all(bind=TEST_ENGINE)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        database.Base.metadata.drop_all(bind=TEST_ENGINE)


@pytest.fixture()
def client(db_session):
    """A TestClient for the real FastAPI app, with get_db swapped for the
    test database above. Imported lazily so collection doesn't require a
    server to be running."""
    import main

    def _get_test_db():
        yield db_session

    main.app.dependency_overrides[main.get_db] = _get_test_db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


@pytest.fixture()
def headers_for():
    """headers_for(user) -> {"Authorization": "Bearer <token>"} for that
    user, minted the same way POST /auth/login does."""

    def _make(user):
        return {"Authorization": f"Bearer {create_access_token(user.id)}"}

    return _make


def q(text, choices, correct_index):
    return {"text": text, "choices": choices, "correct_index": correct_index}


@pytest.fixture()
def school_row(db_session):
    """A single school, for tests that sign users up through the API and
    don't need the full `users` fixture."""
    s = models.School(name="Signup School")
    db_session.add(s)
    db_session.commit()
    db_session.refresh(s)
    return s


@pytest.fixture()
def users(db_session):
    """One of each role, with real login credentials, plus a cohort the
    facilitator leads and the student belongs to -- the minimum needed to
    exercise every role/auth check in the app."""
    pw = hash_password(DEMO_PASSWORD)

    school = models.School(name="Test School", contact_email="office@test.gobez-demo.com")
    school_b = models.School(name="Other School")
    db_session.add_all([school, school_b])
    db_session.flush()

    facilitator = models.User(name="Test Facilitator", role="facilitator", school_id=school.id,
                               email="facilitator@test.gobez-demo.com", hashed_password=pw)
    db_session.add(facilitator)
    db_session.flush()

    cohort = models.Cohort(track="Grade 9-10", start_date=datetime.now(timezone.utc),
                            facilitator_id=facilitator.id, school_id=school.id)
    db_session.add(cohort)
    db_session.flush()

    student = models.User(name="Test Student", role="student", cohort_id=cohort.id, school_id=school.id,
                           email="student@test.gobez-demo.com", hashed_password=pw)
    db_session.add(student)
    db_session.flush()

    # A second facilitator/cohort in the SAME school (used by the "doesn't lead
    # this cohort" facilitator tests).
    other_facilitator = models.User(name="Other Facilitator", role="facilitator", school_id=school.id,
                                     email="other-facilitator@test.gobez-demo.com", hashed_password=pw)
    db_session.add(other_facilitator)
    db_session.flush()

    other_cohort = models.Cohort(track="Grade 9-10", start_date=datetime.now(timezone.utc),
                                  facilitator_id=other_facilitator.id, school_id=school.id)
    db_session.add(other_cohort)

    school_admin_a = models.User(name="School Admin A", role="school_admin", school_id=school.id,
                                  email="schooladmin-a@test.gobez-demo.com", hashed_password=pw)
    db_session.add(school_admin_a)

    # A whole second school: its own admin, facilitator, cohort, and student.
    school_admin_b = models.User(name="School Admin B", role="school_admin", school_id=school_b.id,
                                  email="schooladmin-b@test.gobez-demo.com", hashed_password=pw)
    facilitator_b = models.User(name="Facilitator B", role="facilitator", school_id=school_b.id,
                                 email="facilitator-b@test.gobez-demo.com", hashed_password=pw)
    db_session.add_all([school_admin_b, facilitator_b])
    db_session.flush()
    cohort_b = models.Cohort(track="Grade 9-10", start_date=datetime.now(timezone.utc),
                              facilitator_id=facilitator_b.id, school_id=school_b.id)
    student_b = models.User(name="Student B", role="student", school_id=school_b.id,
                             email="student-b@test.gobez-demo.com", hashed_password=pw)
    db_session.add_all([cohort_b, student_b])

    parent = models.User(name="Test Parent", role="parent", parent_of_id=student.id,
                          email="parent@test.gobez-demo.com", hashed_password=pw)
    db_session.add(parent)

    admin = models.User(name="Test Admin", role="admin",
                         email="admin@test.gobez-demo.com", hashed_password=pw)
    db_session.add(admin)

    db_session.commit()
    for obj in (school, school_b, facilitator, cohort, student, other_facilitator, other_cohort, parent, admin,
                school_admin_a, school_admin_b, facilitator_b, cohort_b, student_b):
        db_session.refresh(obj)

    return {
        "school": school,
        "school_b": school_b,
        "school_admin": school_admin_a,
        "school_admin_b": school_admin_b,
        "facilitator_b": facilitator_b,
        "cohort_b": cohort_b,
        "student_b": student_b,
        "facilitator": facilitator,
        "cohort": cohort,
        "student": student,
        "other_facilitator": other_facilitator,
        "other_cohort": other_cohort,
        "parent": parent,
        "admin": admin,
    }


@pytest.fixture()
def course(db_session, users):
    """One tiny, fully real course: 1 module, 2 chapters (quiz each,
    question 0 is always correct_index=0), 1 assignment, 1 module exam
    (max_retakes=1, so 2 total attempts), 1 final exam (max_retakes=1).
    Small and fast, but exercises the same structure as the real seed."""
    c = models.Course(title="Test Course", track="Grade 9-10", duration_weeks=1)
    db_session.add(c)
    db_session.flush()

    m = models.Module(course_id=c.id, week_number=1, title="Only Module")
    db_session.add(m)
    db_session.flush()

    ch1 = models.Chapter(module_id=m.id, order_index=1, title="Chapter One", lesson_content="...")
    db_session.add(ch1)
    db_session.flush()
    quiz1 = models.Quiz(type="chapter", pass_mark_percent=70.0, max_retakes=None, chapter_id=ch1.id)
    db_session.add(quiz1)
    db_session.flush()
    db_session.add(models.Question(quiz_id=quiz1.id, text="1+1?", choices=["1", "2", "3"], correct_index=1))
    db_session.add(models.Question(quiz_id=quiz1.id, text="2+2?", choices=["3", "4", "5"], correct_index=1))

    ch2 = models.Chapter(module_id=m.id, order_index=2, title="Chapter Two", lesson_content="...")
    db_session.add(ch2)
    db_session.flush()
    quiz2 = models.Quiz(type="chapter", pass_mark_percent=70.0, max_retakes=None, chapter_id=ch2.id)
    db_session.add(quiz2)
    db_session.flush()
    db_session.add(models.Question(quiz_id=quiz2.id, text="3+3?", choices=["5", "6", "7"], correct_index=1))
    db_session.add(models.Question(quiz_id=quiz2.id, text="4+4?", choices=["7", "8", "9"], correct_index=1))

    assignment = models.Assignment(module_id=m.id, title="Test Assignment", description="...")
    db_session.add(assignment)
    db_session.flush()

    module_exam = models.Quiz(type="module", pass_mark_percent=70.0, max_retakes=1, module_id=m.id)
    db_session.add(module_exam)
    db_session.flush()
    for i in range(4):
        db_session.add(models.Question(quiz_id=module_exam.id, text=f"q{i}", choices=["a", "b"], correct_index=0))

    final_exam = models.Quiz(type="final", pass_mark_percent=70.0, max_retakes=1, course_id=c.id)
    db_session.add(final_exam)
    db_session.flush()
    for i in range(4):
        db_session.add(models.Question(quiz_id=final_exam.id, text=f"f{i}", choices=["a", "b"], correct_index=0))

    db_session.commit()
    for obj in (c, m, ch1, quiz1, ch2, quiz2, assignment, module_exam, final_exam):
        db_session.refresh(obj)

    return {
        "course": c, "module": m,
        "chapter1": ch1, "quiz1": quiz1,
        "chapter2": ch2, "quiz2": quiz2,
        "assignment": assignment,
        "module_exam": module_exam,
        "final_exam": final_exam,
    }
