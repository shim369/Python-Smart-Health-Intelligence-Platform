"""分析エージェントの組み立て。"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import cast

from health_intelligence.ai.embeddings import EmbeddingProvider
from health_intelligence.ai.retry_policy import RetryPolicy
from health_intelligence.config import get_embedding_provider
from health_intelligence.insight_agent.llm.gemini_provider import GeminiProvider
from health_intelligence.insight_agent.llm.protocols import LLMProvider
from health_intelligence.insight_agent.llm.rule_based_fake import RuleBasedFakeLLM
from health_intelligence.insight_agent.loop import AgentConfig, HealthInsightAgent
from health_intelligence.insight_agent.prompts import NOTES_RULE
from health_intelligence.insight_agent.services.insight_data_service import InsightDataService
from health_intelligence.insight_agent.services.note_search_service import NoteSearchService
from health_intelligence.insight_agent.tools.builtin import build_default_registry
from health_intelligence.repositories.sqlalchemy import build_uow_factory
from health_intelligence.repositories.unit_of_work import UnitOfWork
from health_intelligence.services.recommendation_service import RecommendationService

AGENT_RETRY_POLICY = RetryPolicy(request_timeout_seconds=40.0)
"""1つの質問で複数回LLMを呼ぶため、1回あたりのTimeoutを既定(60秒)より短くする。

20秒では、混雑時に30秒前後かかる応答がすべて失敗した(2026-12-30の実測)。
"""

QUERY_EMBED_RETRY_POLICY = RetryPolicy(max_attempts=2, request_timeout_seconds=10.0)


def build_llm_provider() -> LLMProvider:
    """`AI_PROVIDER=fake`ならルールベースのFake、それ以外はGemini(config.pyと同じ判定)。"""
    if os.environ.get("AI_PROVIDER", "gemini").lower() == "fake":
        return RuleBasedFakeLLM()
    return GeminiProvider(retry_policy=AGENT_RETRY_POLICY)


def build_insight_agent(
    *,
    llm: LLMProvider | None = None,
    uow_factory: Callable[[], UnitOfWork] | None = None,
    embedder: EmbeddingProvider | None = None,
) -> HealthInsightAgent:
    """全ユーザーで共有できるエージェントを組み立てる(user_idや会話は保持しない)。

    健康スコア・改善提案を含め、DBアクセスはすべて読み取り専用トランザクションで行う。
    """
    # UnitOfWork Protocolの属性は可変で、mypyは具体型のRepositoryを持つ実装を
    # 同一視しないため、castで合わせる(実行時の動作には影響しない)。
    factory = uow_factory or cast(Callable[[], UnitOfWork], build_uow_factory(read_only=True))
    registry = build_default_registry(
        InsightDataService(factory),
        RecommendationService(factory),
        NoteSearchService(factory, embedder or get_embedding_provider(QUERY_EMBED_RETRY_POLICY)),
    )
    return HealthInsightAgent(
        llm or build_llm_provider(), registry, config=AgentConfig(extra_rules=(NOTES_RULE,))
    )
