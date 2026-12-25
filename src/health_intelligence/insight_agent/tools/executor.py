"""エージェントループから見たツール実行のInterface。"""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from health_intelligence.insight_agent.llm.protocols import ToolSpec
from health_intelligence.insight_agent.tools.base import ToolExecution


class ToolExecutor(Protocol):
    """エージェントループが依存するインターフェース。ToolRegistryが実装。"""

    @property
    def names(self) -> list[str]: ...

    def specs(self) -> list[ToolSpec]: ...

    def execute(
        self, user_id: UUID, name: str, arguments: dict[str, Any], locale: str = "ja"
    ) -> ToolExecution: ...

    def close(self) -> None: ...
