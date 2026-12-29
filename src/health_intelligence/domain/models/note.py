"""「AIに質問」のメモ検索で使うDomain Model。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from uuid import UUID

from health_intelligence.domain.enums import NoteKind

BLANK_CHARS = " \t\r\n\u3000"


@dataclass(frozen=True, kw_only=True, slots=True)
class Note:
    """検索対象のメモ1件。`source_id`は元のDailyJournalまたはHealthLogのID。"""

    user_id: UUID
    kind: NoteKind
    source_id: UUID
    text: str | None = field(repr=False)
    """本文。例外やログに出ないよう、reprから除く。"""

    @property
    def is_blank(self) -> bool:
        """空白だけのメモは検索対象にしない(DB側の判定と同じ文字を空白とみなす)。"""
        return not (self.text or "").strip(BLANK_CHARS)


@dataclass(frozen=True, kw_only=True, slots=True)
class NoteHit:
    """検索に当たったメモ。"""

    note_date: date
    kind: NoteKind
    text: str = field(repr=False)
    similarity: float


@dataclass(frozen=True, kw_only=True, slots=True)
class NoteCounts:
    """期間内のメモの件数。`indexed`は、そのうち今の本文で検索できる件数。"""

    total: int
    indexed: int
