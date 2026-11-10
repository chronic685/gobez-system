"""add chapters.video_url

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-07

Optional YouTube link shown above a lesson. Nullable, so existing chapters
are unchanged.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('chapters', sa.Column('video_url', sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('chapters') as batch:
        batch.drop_column('video_url')
