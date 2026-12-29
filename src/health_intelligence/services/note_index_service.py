"""メモ検索用データ(埋め込み)の作成と更新。

メモを保存したServiceが、保存の確定後に`sync`を呼ぶ。検索用データは後から作り直せるため、
失敗してもメモの保存は成功のままにする(`backfill_note_embeddings`で作り直す)。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from itertools import batched
from uuid import UUID

from health_intelligence.ai.embeddings import EmbeddingProvider
from health_intelligence.domain.enums import NoteKind
from health_intelligence.domain.models import DailyJournal, HealthLog, Note
from health_intelligence.logging_config import get_logger
from health_intelligence.repositories.unit_of_work import UnitOfWork

logger = get_logger(__name__)

BATCH_SIZE = 20
"""1回のAPI呼び出しで送るメモの件数。100件では無料枠の1分あたりの上限に達した。"""


def journal_notes(journal: DailyJournal) -> list[Note]:
    """検索対象の2項目。買い物メモなど、ほかの項目は含めない。"""
    return [
        Note(user_id=journal.user_id, kind=kind, source_id=journal.daily_journal_id, text=text)
        for kind, text in (
            (NoteKind.REFLECTION, journal.reflection_memo),
            (NoteKind.IMPROVEMENT, journal.improvement_point),
        )
    ]


def health_note(health_log: HealthLog) -> Note:
    return Note(
        user_id=health_log.user_id,
        kind=NoteKind.HEALTH,
        source_id=health_log.health_log_id,
        text=health_log.memo,
    )


def changed_notes(before: Sequence[Note], after: Sequence[Note]) -> list[Note]:
    """本文が変わったメモだけを返す。`before`に無いメモは、空でなければ対象にする。"""
    old = {(n.kind, n.source_id): n.text for n in before}
    return [n for n in after if (n.text or None) != (old.get((n.kind, n.source_id)) or None)]


class NoteIndexService:
    def __init__(self, uow_factory: Callable[[], UnitOfWork], embedder: EmbeddingProvider) -> None:
        self._uow_factory = uow_factory
        self._embedder = embedder

    @property
    def model_key(self) -> str:
        return self._embedder.model_key

    def sync(self, notes: Sequence[Note]) -> None:
        """保存済みのメモを検索用データに反映する。例外は送出しない。"""
        if not notes:
            return
        try:
            self._remove([n for n in notes if n.is_blank])
            for batch in batched([n for n in notes if not n.is_blank], BATCH_SIZE, strict=False):
                self.index(batch)
        except Exception as e:
            # 例外の文面には本文が含まれうるため、種類だけを残す。
            logger.warning(
                "note indexing failed (%s); %d changed note(s) may need a backfill",
                type(e).__name__,
                len(notes),
            )

    def index(self, notes: Sequence[Note]) -> None:
        """メモを埋め込んで登録する。失敗したら例外を送出する。"""
        # APIの応答を待つ間、DBのトランザクションを開いたままにしない。
        vectors = self._embedder.embed_documents([n.text or "" for n in notes])
        with self._uow_factory() as uow:
            for note, vector in zip(notes, vectors, strict=True):
                uow.note_embeddings.upsert(note, model=self.model_key, vector=vector)
            uow.commit()

    def _remove(self, notes: Sequence[Note]) -> None:
        if not notes:
            return
        with self._uow_factory() as uow:
            for note in notes:
                uow.note_embeddings.delete(note.user_id, note.kind, note.source_id)
            uow.commit()

    def count_pending(self) -> int:
        with self._uow_factory() as uow:
            return uow.note_embeddings.count_pending(model=self.model_key)

    def backfill(self, on_progress: Callable[[int], None] = lambda _: None) -> int:
        """未登録・変更済みのメモをすべて登録し、件数を返す。

        1バッチごとに確定するため、途中で失敗しても、再実行すれば残りから続けられる。
        """
        with self._uow_factory() as uow:
            uow.note_embeddings.delete_orphans()
            uow.commit()
        done = 0
        after: tuple[UUID, NoteKind] | None = None
        while True:
            with self._uow_factory() as uow:
                notes = uow.note_embeddings.list_pending(
                    model=self.model_key, limit=BATCH_SIZE, after=after
                )
            if not notes:
                return done
            self.index(notes)
            done += len(notes)
            on_progress(done)
            # 位置を進めることで、同じメモを二度送り続けることがないようにする。
            after = (notes[-1].source_id, notes[-1].kind)
