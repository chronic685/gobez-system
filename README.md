# Gobez Systems — working prototype

A real, runnable system built around one real course: **Learning How to Learn
& Think** (the Grade 9–10 flagship named in the business plan), implementing
the Assessment Engine, Certification Logic, User Roles, and Data Model from
the System Design Plan.

## What's actually implemented

- **Content hierarchy**: Course → Module (all 12 weeks, fully built out) →
  Chapter → Lesson / Visualize It (a diagram) / Real-Life Example / an
  optional video, exactly as drawn in the System Design Plan. There is no
  chapter-level quiz — by design, assessment happens only at the module exam
  and the final exam, not after every chapter.
- **Assessment engine**: module exams (70% pass, up to 2 retakes), a final
  exam (70% pass, up to 2 retakes, gated behind every module exam), and
  facilitator-graded assignments (0–4 rubric). The data model still supports
  a quiz attached directly to a chapter (nothing is removed from the schema),
  it's just unused by this course's seed data.
- **Certification logic**: a certificate is issued automatically — no manual
  step — the instant a student's record shows every module exam passed, the
  final exam passed, and every assignment graded 2 or higher. Each
  certificate gets a public verification ID.
- **Real authentication**: signup and login with hashed passwords (bcrypt)
  and signed JWTs (`POST /auth/signup`, `POST /auth/login`, `GET /auth/me`).
  Every endpoint that acts as a particular user takes that identity from
  the caller's `Authorization: Bearer <token>` header, never from an id in
  the request — a student can no longer submit a quiz "as" another student
  just by changing a number in the JSON, which the old demo-id design
  allowed. Admin accounts can't self-signup (see "Roles" below); content-
  reading endpoints — course outline, a chapter's lesson+quiz, a quiz's
  questions, certificate verification — stay public reads on purpose, the
  same way certificate verification always was.
- **Roles**: student, facilitator, admin, parent. Every endpoint that
  *changes* data (submitting a quiz/assignment, grading one) checks the
  caller's role server-side, not just in the UI — only a student's own
  token can submit as that student, and a facilitator can only grade
  students in a cohort they actually lead. The parent summary endpoint
  returns completion and certificate status only, never scores or quiz
  content. Students, facilitators, and parents can self-signup; admin
  accounts are created by seeding or by an existing admin.
- **Progress tracking**: a student dashboard, a facilitator cohort overview,
  and a parent view, each showing only what that role is allowed to see.
- **Admin content-authoring UI + API**: a web page at `/admin.html` to
  create and edit courses, modules, chapters, quizzes (with a question
  builder), exams, and assignments — no more writing a Python script or
  calling the API by hand to add a course (see "Adding a new course"
  below). Also covers the user/cohort management an admin needs day to
  day: listing accounts, standing up a cohort, and enrolling a student into
  one. Everything the UI does goes through the same admin API, role-checked
  the same way as everything else, admin only (logged in — see "Running
  it" below).
- **Real database support**: SQLite by default (zero setup), or a real
  Postgres server by setting the `DATABASE_URL` environment variable —
  nothing else in the code changes either way (see "Deploying it" below).
- **Automated test suite**: 69 pytest tests (`backend/tests/`) covering
  signup/login, the assessment engine, certification logic, role
  enforcement via JWT on every endpoint, and the admin content-authoring +
  user/cohort API — including a test that builds a course from nothing
  straight through to a certificate, the same way the admin UI does.
- **Installable web app (PWA)**: a manifest + service worker, so on a phone
  or laptop the browser offers "Install" (an "Install" bar also appears
  in-page when the browser judges it installable) and it opens as its own
  app icon — no app store. After a first successful visit, the app shell and
  the public course content (lessons and quiz questions) still load with no
  connection. Personal and privileged data — a student's progress, the
  facilitator cohort view, login, and the admin pages — always comes
  straight from the network and is never cached, so it is always current
  (and never shown to the wrong person on a shared device); offline, those
  parts simply don't load. A device that has genuinely never loaded the app
  before still needs that first connection, like any web app.

## Scope, on purpose

All 12 weeks of the course are built out here, each with two real chapters
(a lesson, a "Visualize It" diagram, a real-life example, and usually a
short video — no chapter quiz), one assignment, and one module exam — 72
real exam questions total (5 per module exam × 12, plus 12 in the final
exam), not placeholder text. Weeks 1-3 cover how learning and memory
actually work (growth mindset, short- vs. long-term memory, active recall,
the forgetting curve, spaced review); weeks 4-6 cover critical thinking
(facts/opinions/assumptions, weak arguments, the 5 Whys, media literacy,
problem definition, decomposition); weeks 7-9 cover reasoning and decisions
(confirmation bias, correlation vs. causation, tradeoffs, loss aversion,
learning from mistakes, asking for feedback); weeks 10-12 cover focus,
communication, and a capstone that has students apply the whole toolkit to
a real decision and write their own one-page learning system. The System
Design Plan sets the architecture (content hierarchy, assessment engine,
certification logic); the specific week-by-week topics, lesson content, and
diagrams come from this course's own curriculum docs.

Also out of scope, by design (see the System Design Plan's Open Decisions):
offline sync and certificate visual design. Authentication and a real
database are now in (see above) — what's still missing on the hosting side
is an actual deployment running continuously with a real domain and HTTPS;
"Deploying it" below covers getting there.

## Running it

Needs **Python 3.10+**. Commands below work as written on macOS/Linux; on
Windows, swap `python3` → `py` (or `python`) and don't use the `source`
line.

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate   # Windows: py -m venv .venv  &&  .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head        # creates the database tables (schema comes from migrations)
python3 seed_data.py        # inserts the course, demo accounts, etc. (data only)
uvicorn main:app --port 8000
```

The app no longer creates its own tables on startup, so `alembic upgrade
head` is a required first step on any new database (and again after pulling
a change that adds a migration). `seed_data.py` only inserts data; if you
run it before migrating, it stops and tells you to run the migration first.

If Windows (or antivirus software) blocks `.venv\Scripts\python.exe` as a
"virus or potentially unwanted software" — a known false positive some AV
engines raise against freshly-created venv launchers, not anything about
this code — skip the venv entirely rather than granting an exclusion:

```bash
cd backend
pip install --user -r requirements.txt   # installs for your user only, not system-wide
py -m alembic upgrade head
py seed_data.py
py -m uvicorn main:app --port 8000
```

Then open `http://localhost:8000/` — it serves the frontend and the API from
the same origin. Log in with one of the demo accounts the seed script just
printed (also listed here — password is the same for all of them):

| Role        | Email                        | Password      |
|-------------|------------------------------|---------------|
| Student     | `student@gobez-demo.com`     | `password123` |
| Facilitator | `facilitator@gobez-demo.com` | `password123` |
| Parent      | `parent@gobez-demo.com`      | `password123` |
| Admin       | `admin@gobez-demo.com`       | `password123` |

Or tap "Sign up" to create a brand-new student, facilitator, or parent
account (parents link to their child by the child's account email); admin
accounts can't self-signup, by design — see "Roles" above. The session
(a JWT) is kept in the browser's local storage, so staying logged in across
visits works like any real app. "Verify certificate" works without logging
in, same as before.

By default every login is good for 7 days and is signed with an insecure
development secret printed as a warning in the server's console — see
"Production settings" below for setting a real one before this runs
anywhere other than your own machine. Logins and signups are also
rate-limited per IP (10 a minute by default), so hammering the login form
shows "Too many attempts… wait a minute" until the minute is up.

API docs (auto-generated): `http://localhost:8000/docs`

## Adding a new course

Open `http://localhost:8000/admin.html` and log in with the admin demo
account (or any admin account) — then create a course and add modules,
chapters (with their quiz, built question by question), an assignment, a
module exam, and a final exam, all from forms. No Python script needed.

Everything the page does is just calling the admin API below, so scripting
a course instead (useful for bulk-importing many questions at once) works
exactly as well. Every route under `/admin` requires a valid admin JWT
(`Authorization: Bearer <token>`, from `POST /auth/login`); call these
from `http://localhost:8000/docs` (click "Authorize" and paste the token)
or with curl/Postman:

```
POST /admin/courses                        {title, track, duration_weeks}
POST /admin/courses/{course_id}/modules    {week_number, title}
POST /admin/modules/{module_id}/chapters   {order_index, title, lesson_content}
POST /admin/chapters/{chapter_id}/quiz     {pass_mark_percent?, max_retakes?, questions: [...]}
POST /admin/modules/{module_id}/assignment {title, description}
POST /admin/modules/{module_id}/exam       {pass_mark_percent?, max_retakes?, questions: [...]}
POST /admin/courses/{course_id}/final-exam {pass_mark_percent?, max_retakes?, questions: [...]}
POST /admin/quizzes/{quiz_id}/questions    {questions: [...]}   -- grow a question bank later
PATCH /admin/courses/{course_id}           {title?, track?, duration_weeks?}
PATCH /admin/chapters/{chapter_id}         {title?, lesson_content?}
PATCH /admin/quizzes/{quiz_id}             {pass_mark_percent?, max_retakes?, clear_max_retakes?}
GET  /admin/courses                        -- list every course and its module count

GET  /admin/users?role=...                 -- list accounts, optionally filtered by role
POST /admin/cohorts                        {track, facilitator_id}
POST /admin/cohorts/{cohort_id}/enroll/{student_id}
```

Each `questions` entry is `{"text": "...", "choices": ["...", "..."], "correct_index": 0}` —
at least 2 choices, and `correct_index` has to point at one of them, or the
request is rejected. A course built entirely through this API (or the
admin page) works immediately through the normal student/facilitator/
parent endpoints and the same assessment and certification logic as the
hand-authored course — there's no special-casing between the two. See
`backend/admin.py` for the full set of routes and the order they're meant
to be called in, including standing up a new cohort once accounts exist.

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

All against an in-memory SQLite database created fresh per test — running
them never touches your real `gobez.db`. They include migration tests that
build a scratch database from the Alembic migrations and fail if the result
ever differs from `models.py` (so a model change without a migration is
caught), and check that the Postgres SQL creates tables in a valid order.
The rest cover: signup/login
(including duplicate-email and wrong-password rejection, and a parent
linking to their child by email), quiz scoring and answer validation,
retake limits, chapter/module/final-exam gating, assignment grading and
cohort ownership, certificate issuance (every condition, and idempotency),
JWT-based role enforcement on every endpoint in `main.py`, and the admin
API (validation, duplicate protection, PATCH edits, user/cohort
management, and a full build-a-course-to-certificate integration test).

## Where things live

```
backend/
  models.py       SQLAlchemy models — the Data Model table, as code
  auth.py         Password hashing (bcrypt) + JWT issuing/verification,
                  and the get_current_user / require_role dependencies
  assessment.py   Assessment Engine + Certification Logic — the grading,
                  gating, and auto-issuance rules
  seed_data.py    The real course content: lessons, 264 real quiz
                  questions, 12 assignments, plus demo login credentials
  main.py         The API — one route per System Design Plan section
  admin.py        Admin content-authoring + user/cohort management API
  schemas.py      Request/response shapes
  database.py     SQLite by default; reads DATABASE_URL for Postgres
  security.py     Rate limits, CORS allow-list, security headers
  observability.py  Structured request logging + generic-500 handling
  alembic.ini     Alembic config; alembic/ holds env.py and versions/ — the
  alembic/        migration history that creates the schema (the app itself
                  no longer calls create_all)
  tests/          Automated pytest suite (see "Running the tests" above)
frontend/
  index.html      Mobile-first, no frameworks, inline CSS/JS — matches the
                  System Design Plan's low-bandwidth requirement; login/
                  signup screens plus the student/facilitator/parent views
  admin.html      Admin content-authoring page — login, then forms over
                  the admin API, same house style as index.html
  manifest.json   App name, icons, and display mode — what makes it installable
  sw.js           Service worker — app-shell + public-course-content offline
                  cache; /me/, /auth/, /admin/, /school-admin/, /facilitator/
                  are network-only
  icons/          App icons used on the home screen once installed
render.yaml       Render Blueprint — deploys the backend + a managed
                  Postgres database (see "Deploying it" below)
```

## What this proves, concretely

Every rule from the System Design Plan was exercised end to end while
building this, not just written down:

- A student cannot take the final exam until every module exam is passed
  (tested — returns a 400 with a clear message).
- Module/final exam retakes are capped at 2 — a 4th attempt is refused.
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
  with no Python script, was taken by a student from the first lesson
  through to a certificate during testing — the admin-authored path and the
  hand-seeded path run through identical logic.
- A student's own JWT is the only way to act as that student — submitting
  a quiz or assignment with no token, someone else's token, or the wrong
  role's token is refused, not just hidden in the UI.
- The exact same code ran against SQLite locally and, with only
  `DATABASE_URL` changed, against Postgres — nothing in `models.py`,
  `assessment.py`, or `main.py` is SQLite-specific.

## Deploying it

`render.yaml` is a [Render Blueprint](https://render.com/docs/blueprint-spec):
it deploys the FastAPI backend as a web service plus a real managed
Postgres database, so this can run continuously with a public URL instead
of only on your own machine. To use it:

1. Push this repo to GitHub (if you haven't already).
2. In the Render dashboard: **New +** → **Blueprint**, point it at the repo.
   Render reads `render.yaml` and creates both the web service and the
   database, wiring `DATABASE_URL` from one to the other automatically and
   generating a random `JWT_SECRET` for you — neither needs to be typed in
   by hand.
3. Each start runs `alembic upgrade head` before launching the server (see
   `startCommand` in `render.yaml`), which creates the tables on the first
   deploy and applies any new migrations on later ones. That is schema
   only. Once it's deployed, insert the course content and demo accounts
   exactly once: open the web service's **Shell** tab in the Render
   dashboard (needs a paid compute plan — Shell isn't on the free tier; see
   below for seeding without it) and run `python seed_data.py`. Re-running
   it later is harmless: it prints "Already seeded." and changes nothing.

   **The demo accounts' password**: `seed_data.py` only uses the well-known
   `password123` password (the one in "Running it" below) against a local
   SQLite database. Against anything else — Postgres, including this
   Blueprint's `gobez-db` — it refuses that password outright (it's printed
   in this very README, so it would hand out admin access to anyone who's
   read the code) and either uses a password you set in the `SEED_DEMO_PASSWORD`
   environment variable, or generates a random one and prints it once,
   uncopyable from anywhere else. Set a real password or copy the generated
   one down immediately.

   **Seeding without Shell access** (free tier): run `seed_data.py` from
   your own machine, pointed at the live database instead of your local
   one — copy the **External Database URL** from the `gobez-db` page in the
   Render dashboard (keep it private: it embeds the database password) and:
   ```bash
   cd backend
   pip install -r requirements.txt
   DATABASE_URL="<External Database URL>" SEED_DEMO_PASSWORD="<a real password>" python3 seed_data.py
   ```
   (PowerShell: `$env:DATABASE_URL = '...'`, `$env:SEED_DEMO_PASSWORD = '...'`,
   `py seed_data.py`, then `Remove-Item Env:DATABASE_URL,Env:SEED_DEMO_PASSWORD`
   so later commands in that terminal don't still point at the live database.)
4. Visit the service's `.onrender.com` URL. Everything else (signup,
   login, the admin page, certificate verification) works exactly as it
   does locally.

Render's free tier is enough to try this; it sleeps after inactivity and
has real limits, so a real pilot cohort should move to a paid plan before
launch. Deploying anywhere else that can run a Python web service and give
you a Postgres connection string works the same way — set `DATABASE_URL`,
`JWT_SECRET` and `ENV=production` as environment variables (see "Production
settings" below), run `alembic upgrade head` from
`backend/` as part of each deploy, then
`uvicorn main:app --host 0.0.0.0 --port $PORT`.

## Production settings

All configuration is environment variables; the defaults are meant for local
development. `render.yaml` sets the first two for you.

| Variable | What it does |
|---|---|
| `ENV` | Set to `production` on a real deploy. The app then **refuses to start** if `JWT_SECRET` is missing (or is the published dev default), and refuses `*` as a CORS origin, so a deploy can't silently run on the insecure dev settings. Anything else is development. |
| `JWT_SECRET` | Long random string that signs every login token (`openssl rand -hex 32`). Anyone who knows it can forge a login for any user, including the admin. |
| `ALLOWED_ORIGINS` | Comma-separated list of other websites allowed to call the API from a browser, e.g. `https://app.example.com`. Default: localhost only. The bundled frontend is served by the app itself (same origin) and needs no entry, so leave this unset unless a separate site must call the API. |
| `TRUSTED_PROXY_HOPS` | How many reverse proxies sit in front of the app (Render: 1). The rate limiter then takes each visitor's address from the proxy-appended end of `X-Forwarded-For`. **If you deploy behind a proxy and leave this at 0, every visitor shares one login budget.** Don't set it higher than the real number of proxies, or clients can fake their address. |
| `LOGIN_RATE_LIMIT`, `SIGNUP_RATE_LIMIT` | Per-IP limits on `POST /auth/login` and `POST /auth/signup`. Default `10/minute` each. A whole classroom behind one school router shares one address, so raise `SIGNUP_RATE_LIMIT` if a class signs up together. |

**Health check and logs.** `GET /health` needs no login and is never
rate-limited: it returns `200 {"status":"ok"}` only if the database answers a
query, otherwise `503 {"status":"unavailable"}` (the cause goes to the log,
not the caller). `render.yaml` points Render's `healthCheckPath` at it.
Every request writes one JSON line to stdout — time, level, `request_id`,
method, path, status, `duration_ms`, and `user_id` when logged in — which
Render captures with no extra service. Query strings, request bodies and
tokens are never logged. An unhandled error returns the client only
`Internal server error (reference <request_id>)`; the full traceback is
logged once, server-side, under that same id, and every response carries an
`X-Request-ID` header. `LOG_LEVEL` (default `INFO`; `DEBUG` also shows
`/health` polls) sets the verbosity. `render.yaml` starts uvicorn with
`--no-access-log` so its own access log doesn't duplicate these lines.

Every response also carries `X-Content-Type-Options: nosniff` and
`X-Frame-Options: DENY`. The rate-limit counters live in the app's memory:
fine for one web process, but with several workers or instances each counts
on its own (point slowapi at Redis if you scale out).

**Changing the data model later:** edit `models.py`, then from `backend/`
run `alembic revision --autogenerate -m "describe the change"`, read the
generated file in `alembic/versions/` (autogenerate is a draft, not gospel
— on SQLite it can't alter some things in place and on Postgres table
order matters), and commit it with the model change. `alembic upgrade head`
applies it. The migration tests will fail until models and migrations agree.

## Next steps (from the System Design Plan's Open Decisions)

- Actually deploy it (see "Deploying it" above) rather than only running
  it locally, before a real pilot cohort starts.
- Decide on certificate visual design and offline support before the real
  pilot launches.
- Consider a "forgot password" flow and email verification before this
  reaches real students outside a trusted pilot — the current signup
  trusts whatever email address is typed in.
