"""SqlAlchemy + pgvectorによる`NoteEmbeddingRepository`実装。

1ユーザーのメモは多くても数千件のため、近似インデックスは使わず、
`user_id`で絞った全件とのコサイン類似度を正確に計算する。
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    ColumnElement,
    Date,
    String,
    and_,
    cast,
    delete,
    func,
    literal,
    select,
    tuple_,
    union_all,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from health_intelligence.database.schema import (
    DailyJournalORM,
    HealthLogORM,
    NoteEmbeddingORM,
)
from health_intelligence.domain.enums import NoteKind
from health_intelligence.domain.models import Note, NoteCounts, NoteHit
from health_intelligence.domain.models.note import BLANK_CHARS
from health_intelligence.local_time import APP_TIMEZONE


def content_hash(text: str) -> str:
    """本文のSHA-256。DB側の`_sql_hash`と同じ値になる。"""
    return hashlib.sha256(text.encode()).hexdigest()


def _sql_hash(text: ColumnElement[Any]) -> ColumnElement[str]:
    return func.encode(func.sha256(func.convert_to(text, "UTF8")), "hex")


def _notes_query() -> Any:
    """元の記録から、検索対象のメモを1行1件の形で取り出す。"""

    def part(kind: NoteKind, source: Any, note_date: Any, text: Any) -> Any:
        return select(
            source.user_id.label("user_id"),
            literal(kind.value, String).label("kind"),
            source.id.label("source_id"),
            note_date.label("note_date"),
            text.label("text"),
        ).where(func.btrim(text, BLANK_CHARS) != "")

    journal, health = DailyJournalORM, HealthLogORM
    health_date = cast(func.timezone(APP_TIMEZONE.key, health.recorded_at), Date)
    return union_all(
        part(NoteKind.REFLECTION, journal, journal.journal_date, journal.reflection_memo),
        part(NoteKind.IMPROVEMENT, journal, journal.journal_date, journal.improvement_point),
        part(NoteKind.HEALTH, health, health_date, health.memo),
    ).subquery("notes")


_SOURCE_ID = func.coalesce(NoteEmbeddingORM.daily_journal_id, NoteEmbeddingORM.health_log_id)


def _matches(notes: Any, model: str) -> ColumnElement[bool]:
    """メモと、そのメモの今の本文から作ったベクトルの対応。"""
    return and_(
        NoteEmbeddingORM.user_id == notes.c.user_id,
        NoteEmbeddingORM.kind == notes.c.kind,
        _SOURCE_ID == notes.c.source_id,
        NoteEmbeddingORM.model == model,
        NoteEmbeddingORM.content_hash == _sql_hash(notes.c.text),
    )


def _scope(notes: Any, user_id: UUID, start: date | None, end: date | None) -> list[Any]:
    conditions = [notes.c.user_id == user_id]
    if start is not None:
        conditions.append(notes.c.note_date >= start)
    if end is not None:
        conditions.append(notes.c.note_date <= end)
    return conditions


class SqlAlchemyNoteEmbeddingRepository:
    """`repositories.protocols.NoteEmbeddingRepository` を満たす実装。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert(self, note: Note, *, model: str, vector: list[float]) -> None:
        is_health = note.kind is NoteKind.HEALTH
        stmt = insert(NoteEmbeddingORM).values(
            id=uuid4(),
            user_id=note.user_id,
            kind=note.kind.value,
            daily_journal_id=None if is_health else note.source_id,
            health_log_id=note.source_id if is_health else None,
            content_hash=content_hash(note.text or ""),
            model=model,
            embedding=vector,
            updated_at=datetime.now(UTC),
        )
        self._session.execute(
            stmt.on_conflict_do_update(
                constraint=(
                    "uq_note_embeddings_health_log"
                    if is_health
                    else "uq_note_embeddings_journal_kind"
                ),
                set_={
                    name: stmt.excluded[name]
                    for name in ("content_hash", "model", "embedding", "updated_at")
                },
                where=NoteEmbeddingORM.user_id == note.user_id,
            )
        )

    def delete(self, user_id: UUID, kind: NoteKind, source_id: UUID) -> None:
        self._session.execute(
            delete(NoteEmbeddingORM).where(
                NoteEmbeddingORM.user_id == user_id,
                NoteEmbeddingORM.kind == kind.value,
                _SOURCE_ID == source_id,
            )
        )

    def search(
        self,
        user_id: UUID,
        *,
        model: str,
        vector: list[float],
        top_k: int,
        min_similarity: float,
        start: date | None = None,
        end: date | None = None,
    ) -> list[NoteHit]:
        notes = _notes_query()
        distance = NoteEmbeddingORM.embedding.cosine_distance(vector)
        stmt = (
            select(notes.c.note_date, notes.c.kind, notes.c.text, (1 - distance).label("score"))
            .join(NoteEmbeddingORM, _matches(notes, model))
            .where(
                NoteEmbeddingORM.user_id == user_id,
                *_scope(notes, user_id, start, end),
                distance <= 1 - min_similarity,
            )
            .order_by(distance, notes.c.note_date.desc())
            .limit(top_k)
        )
        return [
            NoteHit(
                note_date=row.note_date,
                kind=NoteKind(row.kind),
                text=row.text,
                similarity=float(row.score),
            )
            for row in self._session.execute(stmt)
        ]

    def count(
        self, user_id: UUID, *, model: str, start: date | None = None, end: date | None = None
    ) -> NoteCounts:
        notes = _notes_query()
        stmt = (
            select(func.count(), func.count(NoteEmbeddingORM.id))
            .select_from(notes)
            .outerjoin(NoteEmbeddingORM, _matches(notes, model))
            .where(*_scope(notes, user_id, start, end))
        )
        total, indexed = self._session.execute(stmt).one()
        return NoteCounts(total=total, indexed=indexed)

    def list_pending(
        self, *, model: str, limit: int, after: tuple[UUID, NoteKind] | None = None
    ) -> list[Note]:
        notes = _notes_query()
        stmt = (
            select(notes)
            .outerjoin(NoteEmbeddingORM, _matches(notes, model))
            .where(NoteEmbeddingORM.id.is_(None))
            .order_by(notes.c.source_id, notes.c.kind)
            .limit(limit)
        )
        if after is not None:
            stmt = stmt.where(
                tuple_(notes.c.source_id, notes.c.kind) > tuple_(after[0], after[1].value)
            )
        return [
            Note(
                user_id=row.user_id, kind=NoteKind(row.kind), source_id=row.source_id, text=row.text
            )
            for row in self._session.execute(stmt)
        ]

    def count_pending(self, *, model: str) -> int:
        notes = _notes_query()
        stmt = (
            select(func.count())
            .select_from(notes)
            .outerjoin(NoteEmbeddingORM, _matches(notes, model))
            .where(NoteEmbeddingORM.id.is_(None))
        )
        return self._session.scalars(stmt).one()

    def delete_orphans(self) -> int:
        notes = _notes_query()
        exists = (
            select(notes.c.source_id)
            .where(notes.c.source_id == _SOURCE_ID, notes.c.kind == NoteEmbeddingORM.kind)
            .correlate(NoteEmbeddingORM)
            .exists()
        )
        removed = self._session.scalars(
            delete(NoteEmbeddingORM)
            .where(~exists)
            .returning(NoteEmbeddingORM.id)
            .execution_options(synchronize_session=False)
        )
        return len(removed.all())
