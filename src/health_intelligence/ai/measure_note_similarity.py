"""メモ検索の類似度の下限(`min_similarity`)を決めるための測定。

    uv run python -m health_intelligence.ai.measure_note_similarity [--fake]

送るのは、このファイルに書いた架空のメモと質問だけ。DBには接続しない。
モデルや書式を変えたら測り直し、`ai/embeddings.py`の値を更新する。
"""

from __future__ import annotations

import sys

from health_intelligence.ai.embeddings import (
    EmbeddingProvider,
    GeminiEmbeddingProvider,
    HashingEmbeddingProvider,
)
from health_intelligence.config import load_environment

NOTES = (
    "夜遅くにラーメンを食べてしまい、胃が重くて寝つけなかった",
    "寝る前にスマホを見すぎた。目が冴えて眠れない",
    "スクワットの重量を上げたら膝が少し痛い",
    "仕事の締め切りが重なって、一日中いらいらしていた",
    "朝の散歩をしたら気分がすっきりした",
    "野菜が足りない。明日はサラダを足す",
    "頭痛がひどく、昼まで横になっていた",
    "22時までに布団に入る",
    "コーヒーを午後に3杯飲んだ",
    "友人と会って楽しかった",
    "Skipped the gym because I felt a cold coming on",
    "勉強に集中できた。朝のうちに机に向かうのがよい",
)
RELATED = (
    ("夜食を食べた日", {0}),
    ("寝つきが悪かった理由", {0, 1}),
    ("膝の痛み", {2}),
    ("ストレスを感じた日", {3}),
    ("気分が良かった", {4, 9}),
    ("頭が痛い", {6}),
    ("カフェイン", {8}),
    ("早く寝る", {7}),
    ("When did I skip a workout?", {10}),
    ("days with a headache", {6}),
    ("体調が悪くて運動を休んだ", {10}),
    ("野菜不足", {5}),
)
UNRELATED = (
    "海外旅行の計画",
    "車の修理",
    "確定申告",
    "犬の散歩",
    "歯医者の予約",
    "引っ越し",
    "stock market investment",
    "ギターの練習",
    "花粉症の薬",
    "誕生日プレゼント",
)


def _similarity(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))  # どちらも長さ1に正規化済み


def main() -> None:
    load_environment()
    provider: EmbeddingProvider = (
        HashingEmbeddingProvider() if "--fake" in sys.argv else GeminiEmbeddingProvider()
    )
    notes = provider.embed_documents(NOTES)
    related: list[float] = []
    others: list[float] = []
    for query, expected in RELATED:
        q = provider.embed_query(query)
        scores = [_similarity(q, n) for n in notes]
        order = sorted(range(len(notes)), key=lambda i: -scores[i])
        related += [scores[i] for i in expected]
        rest = max(scores[i] for i in order if i not in expected)
        print(
            f"{'top' if order[0] in expected else 'MISS':>4} {query}: "
            f"関連 {', '.join(f'{scores[i]:.3f}' for i in sorted(expected))} / 他の最大 {rest:.3f}"
        )
    for query in UNRELATED:
        q = provider.embed_query(query)
        others.append(max(_similarity(q, n) for n in notes))
        print(f"  -- {query}: 最大 {others[-1]:.3f}")
    print(f"関連の最小 {min(related):.3f} / 無関係の最大 {max(others):.3f}")
    print(f"現在の下限 {provider.min_similarity}")


if __name__ == "__main__":
    main()
