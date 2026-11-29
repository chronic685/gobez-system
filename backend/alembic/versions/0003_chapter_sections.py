"""split chapter content into Lesson / Visualize It / Real-Life sections

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29

Chapter.lesson_content used to hold the only text a student saw, with the
video (if any) and the quiz bolted on below it on one long page. This adds
the other two sections the course content actually has, so the frontend can
show each as its own page instead of one scroll:

- visualize_description / visualize_notes: the "Visualize It" section's
  description and notes paragraphs.
- visualize_svg: that section's diagram, as a complete standalone <svg ...>
  string the frontend can drop straight into the page.
- real_life_text: the "What It Looks Like in Real Life" section.

All four are nullable: a chapter seeded before this migration (or one an
admin writes without a diagram) simply doesn't show that page.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('chapters') as batch:
        batch.add_column(sa.Column('visualize_description', sa.Text(), nullable=True))
        batch.add_column(sa.Column('visualize_notes', sa.Text(), nullable=True))
        batch.add_column(sa.Column('visualize_svg', sa.Text(), nullable=True))
        batch.add_column(sa.Column('real_life_text', sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('chapters') as batch:
        batch.drop_column('real_life_text')
        batch.drop_column('visualize_svg')
        batch.drop_column('visualize_notes')
        batch.drop_column('visualize_description')
