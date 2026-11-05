# Gobez Systems — working prototype

A real, runnable system built around one real course: **Learning How to Learn
& Think** (the Grade 9–10 flagship named in the business plan), implementing
the Assessment Engine, Certification Logic, User Roles, and Data Model from
the System Design Plan.

## What's actually implemented

- **Content hierarchy**: Course → Module (all 12 weeks, fully built out) →
  Chapter → Lesson, exactly as drawn in the System Design Plan.
- **Assessment engine**: chapter quizzes (70% pass, unlimited retakes, best
  score kept), module exams (70% pass, up to 2 retakes, gated behind every
  chapter quiz in that module), a final exam (70% pass, up to 2 retakes,
  gated behind every module exam), and facilitator-graded assignments (0–4
  rubric).
- **Certification logic**: a certificate is issued automatically — no manual
  step — the instant a student's record shows every chapter quiz passed,
  every module exam passed, the final exam passed, and every assignment
  graded 2 or higher. Each certificate gets a public verification ID.
- **Roles**: student, facilitator, admin, parent. Every endpoint that
  *changes* data (submitting a quiz/assignment, grading one) checks the
  caller's role server-side, not just in the UI — a non-student id can't
  submit a quiz, and a facilitator can only grade students in a cohort they
  actually lead. The parent summary endpoint returns completion and
  certificate status only, never scores or quiz content. There's no
  login/session layer yet (see "Out of scope" below), so the content-reading
  endpoints — course outline, a chapter's lesson+quiz, a quiz's questions —
  don't check who's asking; they're public reads in this prototype, the same
  way the certificate-verification endpoint is on purpose.
- **Progress tracking**: a student dashboard, a facilitator cohort overview,
  and a parent view, each showing only what that role is allowed to see.
- **Admin content-authoring UI + API**: a web page at `/admin.html` to
  create and edit courses, modules, chapters, quizzes (with a question
  builder), exams, and assignments — no more writing a Python script or
  calling the API by hand to add a course (see "Adding a new course"
  below). Everything the UI does goes through the same admin API,
  role-checked the same way as everything else, admin only.
- **Automated test suite**: 53 pytest tests (`backend/tests/`) covering the
  assessment engine, certification logic, role enforcement on every
  endpoint, and the admin content-authoring API — including a test that
  builds a course from nothing straight through to a certificate, the same
  way the admin UI does.
- **Installable web app (PWA)**: a manifest + service worker, so on a phone
  or laptop the browser offers "Install" (an "Install" bar also appears
  in-page when the browser judges it installable) and it opens as its own
  app icon — no app store. After a first successful visit, the app shell and
  the student's own data still load with no connection; a device that has
  genuinely never loaded it before still needs that first connection, like
  any web app.

## Scope, on purpose

All 12 weeks of the course are built out here, each with real lesson
content, two chapter quizzes, one assignment, and one module exam — 264 real
quiz questions total (120 across the 24 chapter quizzes, 120 across the 12
module exams, 24 in the final exam), not placeholder text. Weeks 1-3 cover
how learning and memory actually work (spaced repetition, active recall) and
asking good questions; weeks 4-9 cover reading/note-taking, memory
techniques, evaluating evidence, spotting bad reasoning, problem-solving, and
focus; weeks 10-12 cover feedback, learning from mistakes, and a capstone
that has students revisit their own Week 3 learning plan with everything
they've learned since. The System Design Plan sets the architecture (content
hierarchy, assessment engine, certification logic); the specific week-by-week
topics for this course were designed during the build, since no planning
document specifies them at that level of detail.

Also out of scope, by design (see the System Design Plan's Open Decisions):
authentication/login (demo uses fixed IDs, and — see "Roles" above — the
content-reading endpoints are open reads rather than permission-checked),
hosting choice, offline sync, and certificate visual design.

## Running it

Needs **Python 3.10+**. Commands below work as written on macOS/Linux; on
Windows, swap `python3` → `py` (or `python`) and don't use the `source`
line.

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate   # Windows: py -m venv .venv  &&  .venv\Scripts\activate
pip install -r requirements.txt
python3 seed_data.py        # seeds the course, a demo student, facilitator, and parent
uvicorn main:app --port 8000
```

If Windows (or antivirus software) blocks `.venv\Scripts\python.exe` as a
"virus or potentially unwanted software" — a known false positive some AV
engines raise against freshly-created venv launchers, not anything about
this code — skip the venv entirely rather than granting an exclusion:

```bash
cd backend
pip install --user -r requirements.txt   # installs for your user only, not system-wide
py seed_data.py
py -m uvicorn main:app --port 8000
```

Then open `http://localhost:8000/` — it serves the frontend and the API from
the same origin. Use the role buttons at the top (Student / Facilitator /
Parent / Verify certificate) to see each view; there's no login screen in
this prototype, each button is a fixed demo user (student id 2, facilitator
id 1, parent id 3). The seed script prints the actual ids (and the cohort
id, and a demo admin id) it created — use those if they differ.

API docs (auto-generated): `http://localhost:8000/docs`

## Adding a new course

Open `http://localhost:8000/admin.html` — enter the admin user id the seed
script printed (role `admin`; the seed creates one), then create a course
and add modules, chapters (with their quiz, built question by question),
an assignment, a module exam, and a final exam, all from forms. No Python
script needed.

Everything the page does is just calling the admin API below, so scripting
a course instead (useful for bulk-importing many questions at once) works
exactly as well. Every route under `/admin` requires an existing user with
role `admin` (passed as `admin_id`); call these from
`http://localhost:8000/docs` or with curl/Postman:

```
POST /admin/courses                        {admin_id, title, track, duration_weeks}
POST /admin/courses/{course_id}/modules    {admin_id, week_number, title}
POST /admin/modules/{module_id}/chapters   {admin_id, order_index, title, lesson_content}
POST /admin/chapters/{chapter_id}/quiz     {admin_id, pass_mark_percent?, max_retakes?, questions: [...]}
POST /admin/modules/{module_id}/assignment {admin_id, title, description}
POST /admin/modules/{module_id}/exam       {admin_id, pass_mark_percent?, max_retakes?, questions: [...]}
POST /admin/courses/{course_id}/final-exam {admin_id, pass_mark_percent?, max_retakes?, questions: [...]}
POST /admin/quizzes/{quiz_id}/questions    {admin_id, questions: [...]}   -- grow a question bank later
PATCH /admin/courses/{course_id}           {admin_id, title?, track?, duration_weeks?}
PATCH /admin/chapters/{chapter_id}         {admin_id, title?, lesson_content?}
PATCH /admin/quizzes/{quiz_id}             {admin_id, pass_mark_percent?, max_retakes?, clear_max_retakes?}
GET  /admin/courses?admin_id=...           -- list every course and its module count
```

Each `questions` entry is `{"text": "...", "choices": ["...", "..."], "correct_index": 0}` —
at least 2 choices, and `correct_index` has to point at one of them, or the
request is rejected. A course built entirely through this API (or the
admin page) works immediately through the normal student/facilitator/
parent endpoints and the same assessment and certification logic as the
hand-authored course — there's no special-casing between the two. See
`backend/admin.py` for the full set of routes and the order they're meant
to be called in.

To try installing it: open `http://localhost:8000/` on a phone on the same
network (or in a desktop browser), and either tap the in-page "Install" bar
or use the browser's own install option (e.g. Chrome's install icon in the
address bar). A real deployment needs HTTPS for this to work off localhost;
that's a hosting decision, not a code change.

## Running the tests

```bash
cd backend
pip install pytest httpx --break-system-packages   # if not already installed
pytest
```

53 tests, all against an in-memory SQLite database created fresh per test —
running them never touches your real `gobez.db`. They cover: quiz scoring
and answer validation, retake limits, chapter/module/final-exam gating,
assignment grading and cohort ownership, certificate issuance (every
condition, and idempotency), role enforcement on every endpoint in
`main.py`, and the admin API (validation, duplicate protection, PATCH
edits, and a full build-a-course-to-certificate integration test).

## Where things live

```
backend/
  models.py       SQLAlchemy models — the Data Model table, as code
  assessment.py   Assessment Engine + Certification Logic — the grading,
                  gating, and auto-issuance rules
  seed_data.py    The real course content: lessons, 264 real quiz
                  questions, 12 assignments
  main.py         The API — one route per System Design Plan section
  admin.py        Admin content-authoring API — create/edit courses, modules,
                  chapters, quizzes, assignments without writing Python
  schemas.py      Request/response shapes
  tests/          Automated pytest suite (see "Running the tests" above)
frontend/
  index.html      Mobile-first, no frameworks, inline CSS/JS — matches the
                  System Design Plan's low-bandwidth requirement
  admin.html      Admin content-authoring page — forms over the admin API,
                  same house style as index.html
  manifest.json   App name, icons, and display mode — what makes it installable
  sw.js           Service worker — app-shell + last-seen-data offline cache
  icons/          App icons used on the home screen once installed
```

## What this proves, concretely

Every rule from the System Design Plan was exercised end to end while
building this, not just written down:

- A student cannot take a module exam until every chapter quiz in that
  module is passed (tested — returns a 400 with a clear message).
- A student cannot take the final exam until every module exam is passed.
- Module/final exam retakes are capped at 2 — a 4th attempt is refused.
- Chapter quiz retakes are unlimited, and the best score is what counts.
- The certificate is issued automatically the moment the *last* missing
  condition (an assignment grade, in testing) is met — no one has to
  remember to issue it.
- The parent endpoint genuinely cannot return scores or quiz content, and a
  student calling the parent endpoint gets refused by role, not just hidden
  in the UI.
- A facilitator's cohort overview only ever returns students actually
  enrolled in that cohort, and a facilitator who isn't assigned to a cohort
  is refused rather than shown someone else's students.
- A second course, built entirely through the admin page (`/admin.html`)
  with no Python script, was taken by a student from chapter quiz through
  to a certificate during testing — the admin-authored path and the
  hand-seeded path run through identical logic.

## Next steps (from the System Design Plan's Open Decisions)

- Pick a hosting/tech stack for anything beyond one pilot cohort (SQLite is
  fine for this; it is not for 500 concurrent students).
- Decide on certificate visual design and offline support before the real
  pilot launches.
- Add real authentication once this moves beyond a single demo cohort.
