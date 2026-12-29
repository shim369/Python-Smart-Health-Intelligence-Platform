"""メモの検索(RAG)。読み取り専用で、検索用データの作成や更新はしない。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from health_intelligence.ai.embeddings import EmbeddingProvider
from health_intelligence.ai.errors import AIProviderError
from health_intelligence.domain.models import NoteCounts, NoteHit
from health_intelligence.insight_agent.services.insight_data_service import InvalidRequestError
from health_intelligence.logging_config import get_logger
from health_intelligence.repositories.unit_of_work import UnitOfWork

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class NoteSearchResult:
    hits: list[NoteHit]
    counts: NoteCounts

    @property
    def status(self) -> str:
        """「該当なし」の理由を区別する。検索できないメモを「無い」と答えさせないため。"""
        if self.hits:
            return "found"
        if self.counts.total == 0:
            return "no_notes_in_period"
        if self.counts.indexed == 0:
            return "notes_not_searchable_yet"
        return "no_relevant_notes"


class NoteSearchService:
    def __init__(self, uow_factory: Callable[[], UnitOfWork], embedder: EmbeddingProvider) -> None:
        self._uow_factory = uow_factory
        self._embedder = embedder

    def search(
        self,
        user_id: UUID,
        query: str,
        *,
        top_k: int,
        start: date | None = None,
        end: date | None = None,
    ) -> NoteSearchResult:
        if not query.strip():
            raise InvalidRequestError("query must not be blank")
        if start is not None and end is not None and end < start:
            raise InvalidRequestError("end_date must be on or after start_date")
        model = self._embedder.model_key
        with self._uow_factory() as uow:
            counts = uow.note_embeddings.count(user_id, model=model, start=start, end=end)
        if counts.indexed == 0:
            return NoteSearchResult([], counts)
        try:
            vector = self._embedder.embed_query(query)
        except AIProviderError as e:
            logger.warning("note search query embedding failed (%s)", type(e).__name__)
            raise InvalidRequestError(
                "note search is temporarily unavailable; do not retry, tell the user"
            ) from None
        if not any(vector):  # 長さ0のベクトルとは類似度を計算できない
            return NoteSearchResult([], counts)
        with self._uow_factory() as uow:
            hits = uow.note_embeddings.search(
                user_id,
                model=model,
                vector=vector,
                top_k=top_k,
                min_similarity=self._embedder.min_similarity,
                start=start,
                end=end,
            )
        return NoteSearchResult(hits, counts)
