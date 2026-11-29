"""SQLAlchemy models — mirrors the Data Model table in the System Design Plan.

Course -> Module -> Chapter is the content hierarchy. Quiz rows attach to a
Chapter (chapter quiz), a Module (module exam), or a Course (final exam) —
exactly one of those three foreign keys is set, matching "type" below.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, Integer, String, Float, Text, ForeignKey, DateTime, JSON
)
from sqlalchemy.orm import relationship

from database import Base


def utcnow():
    return datetime.now(timezone.utc)


class School(Base):
    __tablename__ = "schools"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    contact_email = Column(String, nullable=True)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    # student | facilitator | school_admin | admin | parent
    role = Column(String, nullable=False)
    contact = Column(String, nullable=True)
    # Required for school_admin, facilitator, student; null for admin (platform-wide)
    # and parent (their school is implied by their child). Enforced where users are
    # created (signup, admin school-admin creation), not by a DB constraint, because
    # the nullability depends on role.
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=True)
    email = Column(String, unique=True, nullable=True, index=True)  # nullable: old demo rows predate login
    hashed_password = Column(String, nullable=True)
    parent_of_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    cohort_id = Column(Integer, ForeignKey("cohorts.id"), nullable=True)  # students only

    parent_of = relationship("User", remote_side=[id])
    cohort = relationship("Cohort", foreign_keys=[cohort_id])


class Cohort(Base):
    __tablename__ = "cohorts"
    id = Column(Integer, primary_key=True)
    track = Column(String, nullable=False)  # e.g. "Grade 9-10"
    start_date = Column(DateTime, nullable=False)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False)
    facilitator_id = Column(Integer, ForeignKey("users.id"))

    facilitator = relationship("User", foreign_keys=[facilitator_id])


class Course(Base):
    __tablename__ = "courses"
    id = Column(Integer, primary_key=True)
    title = Column(String, nullable=False)
    track = Column(String, nullable=False)
    duration_weeks = Column(Integer, nullable=False)

    modules = relationship(
        "Module", back_populates="course", order_by="Module.week_number"
    )


class Module(Base):
    __tablename__ = "modules"
    id = Column(Integer, primary_key=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    week_number = Column(Integer, nullable=False)
    title = Column(String, nullable=False)

    course = relationship("Course", back_populates="modules")
    chapters = relationship(
        "Chapter", back_populates="module", order_by="Chapter.order_index"
    )
    assignment = relationship("Assignment", back_populates="module", uselist=False)


class Chapter(Base):
    __tablename__ = "chapters"
    id = Column(Integer, primary_key=True)
    module_id = Column(Integer, ForeignKey("modules.id"), nullable=False)
    order_index = Column(Integer, nullable=False)
    title = Column(String, nullable=False)
    lesson_content = Column(Text, nullable=False)  # stand-in for video/PDF/voice note
    video_url = Column(String, nullable=True)  # optional YouTube link, shown near the end of the chapter
    # "Visualize It" section: a short description, optional follow-up notes, and
    # the diagram itself as a complete standalone <svg ...> string -- nullable
    # because a chapter seeded before this migration, or one an admin writes
    # without a diagram, simply has no Visualize It page.
    visualize_description = Column(Text, nullable=True)
    visualize_notes = Column(Text, nullable=True)
    visualize_svg = Column(Text, nullable=True)
    # "What It Looks Like in Real Life" section.
    real_life_text = Column(Text, nullable=True)

    module = relationship("Module", back_populates="chapters")
    quiz = relationship("Quiz", back_populates="chapter", uselist=False)


class Assignment(Base):
    __tablename__ = "assignments"
    id = Column(Integer, primary_key=True)
    module_id = Column(Integer, ForeignKey("modules.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=False)

    module = relationship("Module", back_populates="assignment")


class Question(Base):
    __tablename__ = "questions"
    id = Column(Integer, primary_key=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id"), nullable=False)
    text = Column(Text, nullable=False)
    choices = Column(JSON, nullable=False)  # list[str]
    correct_index = Column(Integer, nullable=False)

    quiz = relationship("Quiz", back_populates="questions")


class Quiz(Base):
    __tablename__ = "quizzes"
    id = Column(Integer, primary_key=True)
    type = Column(String, nullable=False)  # chapter | module | final
    pass_mark_percent = Column(Float, nullable=False, default=70.0)
    max_retakes = Column(Integer, nullable=True)  # None = unlimited

    chapter_id = Column(Integer, ForeignKey("chapters.id"), nullable=True)
    module_id = Column(Integer, ForeignKey("modules.id"), nullable=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=True)

    chapter = relationship("Chapter", back_populates="quiz")
    questions = relationship("Question", back_populates="quiz")


class Submission(Base):
    __tablename__ = "submissions"
    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    quiz_id = Column(Integer, ForeignKey("quizzes.id"), nullable=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), nullable=True)
    score = Column(Float, nullable=True)  # quiz: percent 0-100; assignment: 0-4 rubric; null = ungraded
    attempt_number = Column(Integer, nullable=False, default=1)
    graded_by = Column(Integer, ForeignKey("users.id"), nullable=True)  # facilitator, assignments only
    submitted_at = Column(DateTime, default=utcnow)


class Certificate(Base):
    __tablename__ = "certificates"
    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    issue_date = Column(DateTime, default=utcnow)
    verification_id = Column(
        String, unique=True, default=lambda: uuid.uuid4().hex[:12].upper()
    )
