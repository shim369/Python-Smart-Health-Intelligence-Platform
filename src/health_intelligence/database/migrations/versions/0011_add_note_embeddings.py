"""add note_embeddings

「AIに質問」のメモ検索用に、pgvector拡張とnote_embeddingsテーブルを追加する。
既存のテーブルは変更しない。既存のメモの登録は、適用後に
`python -m health_intelligence.services.backfill_note_embeddings`で行う。

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "note_embeddings",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column(
            "daily_journal_id",
            UUID(as_uuid=True),
            sa.ForeignKey("daily_journals.id", ondelete="CASCADE"),
        ),
        sa.Column(
            "health_log_id",
            UUID(as_uuid=True),
            sa.ForeignKey("health_logs.id", ondelete="CASCADE"),
        ),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(kind IN ('reflection', 'improvement')"
            " AND daily_journal_id IS NOT NULL AND health_log_id IS NULL)"
            " OR (kind = 'health' AND health_log_id IS NOT NULL AND daily_journal_id IS NULL)",
            name="ck_note_embeddings_source",
        ),
        sa.UniqueConstraint("daily_journal_id", "kind", name="uq_note_embeddings_journal_kind"),
        sa.UniqueConstraint("health_log_id", name="uq_note_embeddings_health_log"),
    )
    op.create_index("ix_note_embeddings_user_id", "note_embeddings", ["user_id"])


def downgrade() -> None:
    # vector拡張は、ほかで使われている可能性があるため残す。
    op.drop_table("note_embeddings")
