"""メモの検索のうち、SQL(pgvector)が担う部分のIntegration Test。

test_user_isolation.pyと同じく、テスト用のPostgreSQLに対してのみ実行する。
"""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import UTC, date, datetime, time
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from health_intelligence.ai.embeddings import HashingEmbeddingProvider
from health_intelligence.ai.errors import AITimeoutError
from health_intelligence.domain.enums import NoteKind
from health_intelligence.domain.models import DailyJournal, HealthLog, Note, User
from health_intelligence.insight_agent.services.note_search_service import NoteSearchService
from health_intelligence.local_time import local_datetime
from health_intelligence.services.daily_journal_service import DailyJournalService
from health_intelligence.services.health_service import HealthService
from health_intelligence.services.note_index_service import NoteIndexService

pytestmark = pytest.mark.skipif(
    os.environ.get("DATABASE_URL") is None,
    reason="DATABASE_URL が未設定のためIntegration Testをスキップ",
)

DAY = date(2026, 11, 2)


class Embedder(HashingEmbeddingProvider):
    def __init__(self) -> None:
        self.calls = 0
        self.fail = False

    def embed_documents(self, texts):
        self.calls += 1
        if self.fail:
            raise AITimeoutError("timeout")
        return super().embed_documents(texts)


def _factory(*, read_only: bool = False):
    from health_intelligence.repositories.sqlalchemy import build_uow_factory

    return build_uow_factory(read_only=read_only)


def _add_user() -> UUID:
    user_id = uuid4()
    with _factory()() as uow:
        uow.users.add(
            User(
                user_id=user_id,
                email=f"{user_id}@example.com",
                display_name="test",
                created_at=datetime.now(UTC),
            )
        )
        uow.commit()
    return user_id


@pytest.fixture
def env():
    embedder = Embedder()
    index = NoteIndexService(_factory(), embedder)
    # 質問中と同じく、検索は読み取り専用のトランザクションで行う
    search = NoteSearchService(_factory(read_only=True), embedder)
    return SimpleNamespace(
        user=_add_user(),
        other=_add_user(),
        embedder=embedder,
        index=index,
        journals=DailyJournalService(_factory(), index),
        health=HealthService(_factory(), index),
        find=lambda user_id, query, **kw: search.search(user_id, query, top_k=5, **kw),
    )


def _journal(user_id: UUID, day: date = DAY, **fields) -> DailyJournal:
    return DailyJournal(daily_journal_id=uuid4(), user_id=user_id, journal_date=day, **fields)


def _health(user_id: UUID, memo: str, day: date = DAY, hour: int = 8) -> HealthLog:
    return HealthLog(
        health_log_id=uuid4(),
        user_id=user_id,
        recorded_at=local_datetime(day, time(hour)),
        memo=memo,
    )


def _texts(result) -> list[str]:
    return [h.text for h in result.hits]


def test_ranking_threshold_and_user_isolation(env) -> None:
    env.journals.save_journal(
        _journal(env.user, reflection_memo="残業で疲れた", improvement_point="残業を減らす")
    )
    env.health.record_health_log(_health(env.user, "散歩して元気"))
    env.journals.save_journal(_journal(env.other, reflection_memo="残業で疲れた(他の人)"))

    result = env.find(env.user, "残業で疲れた")
    assert result.status == "found" and (result.counts.total, result.counts.indexed) == (3, 3)
    assert result.hits[0].text == "残業で疲れた" and result.hits[0].note_date == DAY
    assert result.hits[0].similarity == pytest.approx(1.0, abs=1e-5)
    scores = [h.similarity for h in result.hits]
    assert scores == sorted(scores, reverse=True) and min(scores) >= env.embedder.min_similarity
    assert not any("他の人" in t or "散歩" in t for t in _texts(result))

    unrelated = env.find(env.user, "xyz")
    assert unrelated.hits == [] and unrelated.status == "no_relevant_notes"
    assert env.find(uuid4(), "残業で疲れた").status == "no_notes_in_period"


def test_period_includes_both_ends_in_japan_time(env) -> None:
    for day in (date(2026, 11, 1), DAY, date(2026, 11, 3)):
        # 0時台(JST)はUTCでは前日になる
        env.health.record_health_log(_health(env.user, "頭痛", day, hour=0))

    def days(**period) -> set[date]:
        return {h.note_date for h in env.find(env.user, "頭痛", **period).hits}

    assert days(start=DAY, end=DAY) == {DAY}
    assert days(start=DAY) == {DAY, date(2026, 11, 3)}
    assert days(end=DAY) == {date(2026, 11, 1), DAY}
    assert env.find(env.user, "頭痛", start=date(2027, 1, 1)).status == "no_notes_in_period"


def test_edits_and_deletes_are_reflected(env) -> None:
    journal, log = _journal(env.user, reflection_memo="腰痛がつらい"), _health(env.user, "腰痛")
    env.journals.save_journal(journal)
    env.health.record_health_log(log)
    assert len(env.find(env.user, "腰痛").hits) == 2

    env.journals.save_journal(replace(journal, reflection_memo="よく眠れた"))
    assert _texts(env.find(env.user, "腰痛")) == ["腰痛"]
    assert _texts(env.find(env.user, "よく眠れた")) == ["よく眠れた"]

    env.health.delete_health_log(env.user, log.health_log_id)
    assert env.find(env.user, "腰痛").hits == []
    env.journals.save_journal(replace(journal, reflection_memo=None))
    assert env.find(env.user, "よく眠れた").status == "no_notes_in_period"


def test_failed_edit_hides_the_old_text_until_the_backfill(env) -> None:
    journal = _journal(env.user, reflection_memo="腰痛がつらい")
    env.journals.save_journal(journal)
    env.embedder.fail = True
    env.journals.save_journal(replace(journal, reflection_memo="肩こりがつらい"))
    with _factory()() as uow:
        saved = uow.daily_journals.get_by_date(env.user, DAY)
    assert saved.reflection_memo == "肩こりがつらい"  # メモの保存は成功している
    assert env.find(env.user, "腰痛がつらい").status == "notes_not_searchable_yet"

    env.embedder.fail = False
    env.index.backfill()
    assert _texts(env.find(env.user, "肩こり")) == ["肩こりがつらい"]


def test_backfill_registers_existing_notes_once(env) -> None:
    # 検索用データを作らずに保存する(この機能より前のメモと同じ状態)
    health = HealthService(_factory())
    health.record_health_logs(
        [_health(env.user, f"頭痛 {i}\u3000メモ\n") for i in range(45)] + [_health(env.user, " \n")]
    )
    DailyJournalService(_factory()).save_journal(
        _journal(env.user, reflection_memo="頭痛", improvement_point="早く寝る")
    )
    assert env.index.count_pending() >= 47
    assert env.index.backfill() >= 47
    assert env.index.count_pending() == 0
    counts = env.find(env.user, "頭痛").counts
    assert (counts.total, counts.indexed) == (47, 47)

    calls = env.embedder.calls
    assert env.index.backfill() == 0 and env.embedder.calls == calls


def test_backfill_removes_rows_whose_note_became_blank(env) -> None:
    journal = _journal(env.user, reflection_memo="頭痛")
    env.journals.save_journal(journal)
    DailyJournalService(_factory()).save_journal(replace(journal, reflection_memo=None))
    env.index.backfill()
    with _factory()() as uow:
        count = text("SELECT count(*) FROM note_embeddings WHERE user_id = :u")
        assert uow._session.scalar(count, {"u": env.user}) == 0


def test_another_model_is_not_compared(env) -> None:
    env.journals.save_journal(_journal(env.user, reflection_memo="頭痛"))
    with _factory(read_only=True)() as uow:
        counts = uow.note_embeddings.count(env.user, model="other")
    assert (counts.total, counts.indexed) == (1, 0)


def test_index_cannot_be_written_while_answering(env) -> None:
    log = _health(env.user, "頭痛")
    HealthService(_factory()).record_health_log(log)
    note = Note(user_id=env.user, kind=NoteKind.HEALTH, source_id=log.health_log_id, text="頭痛")
    with (
        _factory(read_only=True)() as uow,
        pytest.raises(DBAPIError, match="read-only transaction") as raised,
    ):
        uow.note_embeddings.upsert(note, model="m", vector=[0.0] * 768)
    assert str(env.user) not in str(raised.value)  # SQLの値を例外に出さない
