"""既存のメモを、検索用データに一括登録するスクリプト。

    uv run python -m health_intelligence.services.backfill_note_embeddings --dry-run
    uv run python -m health_intelligence.services.backfill_note_embeddings

接続先は`DATABASE_URL`。未登録、または登録後に本文が変わったメモだけを処理するため、
何度実行してもよい。`AI_PROVIDER=gemini`では、メモ本文がGemini APIへ送られる。
本文は表示もログ出力もしない。
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable
from typing import cast

from sqlalchemy.engine import make_url

from health_intelligence.ai.errors import AIProviderError
from health_intelligence.ai.retry_policy import RetryPolicy
from health_intelligence.config import get_embedding_provider, load_environment
from health_intelligence.repositories.sqlalchemy import build_uow_factory
from health_intelligence.repositories.unit_of_work import UnitOfWork
from health_intelligence.services.note_index_service import NoteIndexService

_RETRY_POLICY = RetryPolicy(max_attempts=4, base_delay_seconds=15.0, request_timeout_seconds=30.0)
"""無料枠の1分あたりの上限に達しても、待って続けられるようにする。"""


def main() -> int:
    parser = argparse.ArgumentParser(description="既存のメモを検索用データに登録する")
    parser.add_argument("--dry-run", action="store_true", help="件数だけを表示し、何も変更しない")
    args = parser.parse_args()

    load_environment()
    # castの理由は`insight_agent/factory.py`と同じ(実行時の動作には影響しない)。
    uow_factory = cast(Callable[[], UnitOfWork], build_uow_factory())
    service = NoteIndexService(uow_factory, get_embedding_provider(_RETRY_POLICY))
    host = make_url(os.environ["DATABASE_URL"]).host
    pending = service.count_pending()
    print(f"接続先: {host} / モデル: {service.model_key} / 未登録のメモ: {pending}件")
    if args.dry_run:
        return 0
    try:
        done = service.backfill(lambda n: print(f"  {n}件 登録済み"))
    except AIProviderError as e:
        print(f"途中で止まりました({type(e).__name__})。再実行すると続きから登録します。")
        return 1
    print(f"完了: {done}件を登録しました。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
