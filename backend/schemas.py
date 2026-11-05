"""Pydantic request/response shapes for the API."""
from typing import Optional
from pydantic import BaseModel


class QuizSubmitIn(BaseModel):
    student_id: int
    answers: list[int]


class AssignmentSubmitIn(BaseModel):
    student_id: int


class AssignmentGradeIn(BaseModel):
    facilitator_id: int
    score: float


class QuizSubmitOut(BaseModel):
    submission_id: int
    score_percent: float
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
    admin_id: int
    title: str
    track: str
    duration_weeks: int


class AdminCourseUpdateIn(BaseModel):
    admin_id: int
    title: Optional[str] = None
    track: Optional[str] = None
    duration_weeks: Optional[int] = None


class AdminModuleIn(BaseModel):
    admin_id: int
    week_number: int
    title: str


class AdminChapterIn(BaseModel):
    admin_id: int
    order_index: int
    title: str
    lesson_content: str


class AdminChapterUpdateIn(BaseModel):
    admin_id: int
    title: Optional[str] = None
    lesson_content: Optional[str] = None


class AdminQuizIn(BaseModel):
    admin_id: int
    pass_mark_percent: float = 70.0
    max_retakes: Optional[int] = None  # None = unlimited (chapter quizzes default to this)
    questions: list[QuestionIn] = []


class AdminQuizUpdateIn(BaseModel):
    admin_id: int
    pass_mark_percent: Optional[float] = None
    max_retakes: Optional[int] = None
    clear_max_retakes: bool = False  # set true to make retakes unlimited again (max_retakes=None)


class AdminQuestionsAppendIn(BaseModel):
    admin_id: int
    questions: list[QuestionIn]


class AdminAssignmentIn(BaseModel):
    admin_id: int
    title: str
    description: str
