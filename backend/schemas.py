"""Pydantic request/response shapes for the API."""
from typing import Optional
from pydantic import BaseModel, EmailStr


# ---------- Auth ----------

class SignupIn(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: str  # student | facilitator | parent -- admin/school_admin are rejected at signup, see main.py
    child_email: Optional[str] = None  # parents only: links to the student's account
    school_id: Optional[int] = None  # required for student and facilitator; must be a real school


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    name: str
    role: str


# ---------- Assessment ----------

class QuizSubmitIn(BaseModel):
    answers: list[int]


class AssignmentGradeIn(BaseModel):
    score: float


class QuizSubmitOut(BaseModel):
    submission_id: int
    score_percent: float
    grade: str  # letter grade, computed from score_percent (see grading.py); not stored
    passed: bool
    attempt_number: int
    certificate_issued: bool
    verification_id: Optional[str] = None


# ---------- Admin content-authoring ----------

class QuestionIn(BaseModel):
    text: str
    choices: list[str]
    correct_index: int


class AdminCourseIn(BaseModel):
    title: str
    track: str
    duration_weeks: int


class AdminCourseUpdateIn(BaseModel):
    title: Optional[str] = None
    track: Optional[str] = None
    duration_weeks: Optional[int] = None


class AdminModuleIn(BaseModel):
    week_number: int
    title: str


class AdminChapterIn(BaseModel):
    order_index: int
    title: str
    lesson_content: str
    video_url: Optional[str] = None
    visualize_description: Optional[str] = None
    visualize_notes: Optional[str] = None
    visualize_svg: Optional[str] = None
    real_life_text: Optional[str] = None


class AdminChapterUpdateIn(BaseModel):
    title: Optional[str] = None
    lesson_content: Optional[str] = None
    video_url: Optional[str] = None
    visualize_description: Optional[str] = None
    visualize_notes: Optional[str] = None
    visualize_svg: Optional[str] = None
    real_life_text: Optional[str] = None


class AdminQuizIn(BaseModel):
    pass_mark_percent: float = 70.0
    max_retakes: Optional[int] = None  # None = unlimited (chapter quizzes default to this)
    questions: list[QuestionIn] = []


class AdminQuizUpdateIn(BaseModel):
    pass_mark_percent: Optional[float] = None
    max_retakes: Optional[int] = None
    clear_max_retakes: bool = False  # set true to make retakes unlimited again (max_retakes=None)


class AdminQuestionsAppendIn(BaseModel):
    questions: list[QuestionIn]


class AdminAssignmentIn(BaseModel):
    title: str
    description: str


class AdminCohortIn(BaseModel):
    track: str
    facilitator_id: int
    school_id: Optional[int] = None  # optional; if given it must match the facilitator's school


class AdminSchoolIn(BaseModel):
    name: str
    contact_email: Optional[str] = None


class AdminSchoolAdminIn(BaseModel):
    name: str
    email: EmailStr
    password: str


class SchoolAdminCohortIn(BaseModel):
    track: str
    facilitator_id: int
