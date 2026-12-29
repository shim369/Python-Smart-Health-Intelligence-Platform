"""メモ検索用の埋め込み(EmbeddingProvider)。

- GeminiEmbeddingProvider: Gemini埋め込みAPI。
- HashingEmbeddingProvider: `AI_PROVIDER=fake`用。APIキー不要で決定的。意味は理解しないが、
  文字の重なりに応じた類似度が出るため、テストと画面の確認に使える。

APIへ送るのはメモ本文(または検索語)だけで、user_idやメールアドレスは送らない。
本文は例外メッセージにもログにも含めない。
"""

from __future__ import annotations

import hashlib
import math
import os
import time
import unicodedata
from collections.abc import Callable, Sequence
from typing import Any, Protocol

from google import genai
from google.genai import errors, types

from health_intelligence.ai.errors import (
    AIProviderError,
    AIRateLimitError,
    AIServiceUnavailableError,
    AITimeoutError,
    AIValidationError,
)
from health_intelligence.ai.retry import call_with_retry
from health_intelligence.ai.retry_policy import DEFAULT_RETRY_POLICY, RetryPolicy

EMBEDDING_DIMENSIONS = 768
"""DBの列(`vector(768)`)と一致させる。変えるときはマイグレーションが必要。"""
MAX_EMBED_CHARS = 4000
"""埋め込むのは先頭のこの文字数まで(モデルの入力上限8,192トークンに収める)。"""

GEMINI_EMBEDDING_MODEL = "gemini-embedding-2"


class EmbeddingProvider(Protocol):
    @property
    def model_key(self) -> str:
        """モデル・次元数・書式を表す名前。違う名前のベクトルどうしは比較できない。"""
        ...

    @property
    def min_similarity(self) -> float:
        """これ未満のコサイン類似度は「関連なし」とみなす。モデルごとに値の出方が違う。"""
        ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class HashingEmbeddingProvider:
    """文字1〜3-gramを符号付きハッシュで固定次元に落とし、L2正規化したベクトル。"""

    model_key = f"fake-hashing/{EMBEDDING_DIMENSIONS}/v1"
    min_similarity = 0.2

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        norm = unicodedata.normalize("NFKC", text[:MAX_EMBED_CHARS]).lower()
        vec = [0.0] * EMBEDDING_DIMENSIONS
        for n in (1, 2, 3):
            for i in range(len(norm) - n + 1):
                gram = norm[i : i + n]
                if gram.isspace():
                    continue
                # Pythonのhash()は起動ごとに変わるため使わない。
                h = int.from_bytes(hashlib.sha256(gram.encode()).digest()[:8], "big")
                # 長いn-gramほど情報量が多いので重みを大きくする。
                vec[h % EMBEDDING_DIMENSIONS] += (1.0 if (h >> 63) & 1 else -1.0) * n
        length = math.sqrt(sum(v * v for v in vec))
        return [v / length for v in vec] if length > 0 else vec


class GeminiEmbeddingProvider:
    """Gemini埋め込みAPI。クライアントは最初の呼び出しまで作らない
    (APIキーが無くても、メモの保存と画面の表示は動くようにするため)。"""

    model_key = f"{GEMINI_EMBEDDING_MODEL}/{EMBEDDING_DIMENSIONS}/v1"
    min_similarity = 0.7
    """架空のメモでの実測(2026-12-30): 関連するメモは0.75以上、無関係な質問は大半が0.67以下
    (`ai/measure_note_similarity.py`)。"""

    def __init__(
        self,
        *,
        retry_policy: RetryPolicy = DEFAULT_RETRY_POLICY,
        client: Any | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._policy = retry_policy
        self._client = client
        self._sleep = sleep

    # 書式は公式ドキュメントの検索用の指定。task_typeはこのモデルでは使えない。
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed([f"title: none | text: {t[:MAX_EMBED_CHARS]}" for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._embed([f"task: search result | query: {text[:MAX_EMBED_CHARS]}"])[0]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        return call_with_retry(
            lambda: self._embed_once(texts),
            policy=self._policy,
            sleep=self._sleep,
            label="Gemini embed",
        )

    def _get_client(self) -> Any:
        if self._client is None:
            key = os.environ.get("GEMINI_API_KEY")
            if not key:
                raise AIProviderError("GEMINI_API_KEY is not set")
            self._client = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(
                    retry_options=types.HttpRetryOptions(attempts=1),
                    timeout=int(self._policy.request_timeout_seconds * 1000),
                ),
            )
        return self._client

    def _embed_once(self, texts: list[str]) -> list[list[float]]:
        client = self._get_client()
        try:
            # 文字列のリストをそのまま渡すと、全体が1本のベクトルに合成される。
            # 1件ずつContentで包む。
            response = client.models.embed_content(
                model=GEMINI_EMBEDDING_MODEL,
                contents=[types.Content(parts=[types.Part(text=t)]) for t in texts],
                config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSIONS),
            )
        except errors.APIError as e:
            # APIの応答文に入力が含まれうるため、コードだけを残す(from Noneで連鎖も切る)。
            if e.code == 429:
                raise AIRateLimitError("embedding rate limit") from None
            if e.code == 503:
                raise AIServiceUnavailableError("embedding service unavailable") from None
            raise AIProviderError(f"embedding API error {e.code}") from None
        except Exception as e:
            name = type(e).__name__
            if isinstance(e, TimeoutError) or "Timeout" in name:
                raise AITimeoutError("embedding request timed out") from None
            raise AIProviderError(f"embedding request failed: {name}") from None
        vectors = [list(e.values or []) for e in (response.embeddings or [])]
        if len(vectors) != len(texts) or any(len(v) != EMBEDDING_DIMENSIONS for v in vectors):
            raise AIValidationError("embedding response does not match the request")
        return vectors
