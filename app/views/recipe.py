"""AIレシピ生成・履歴ページ。"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from uuid import UUID

# インポート前に app/ ディレクトリを sys.path へ追加
app_dir = Path(__file__).resolve().parents[1]
if str(app_dir) not in sys.path:
    sys.path.insert(0, str(app_dir))

import streamlit as st  # noqa: E402
from auth_guard import require_login  # noqa: E402
from components.recipe_card import render_recipe_card  # noqa: E402
from i18n import t  # noqa: E402
from services import get_recipe_service, prefetch  # noqa: E402

from health_intelligence.ai.errors import AIProviderError  # noqa: E402
from health_intelligence.config import uses_sample_ai  # noqa: E402

auth_state = require_login()
user_id = auth_state.require_user_id()

st.title(":material/restaurant_menu: " + t("AIレシピ"))

recipe_service = get_recipe_service()

with st.container(key="panel-recipe-generate"):
    st.subheader(t("レシピを生成する"))
    if uses_sample_ai():
        st.info(
            t(
                "見本モードで動いています。レシピはAIが考えたものではなく、"
                "食材の種類ごとに決めた手順を組み合わせた見本です。"
            )
        )
    ingredients_text = st.text_area(
        t("使いたい食材(改行またはカンマ区切り)"),
        placeholder=t("鶏むね肉\nブロッコリー\n卵"),
    )

    if st.button(t("レシピを生成")):
        # 日本語入力で打たれる「、」と全角カンマも区切りとして扱う
        ingredient_names = [
            name.strip() for name in re.split(r"[,、\uff0c\n]", ingredients_text) if name.strip()
        ]
        if not ingredient_names:
            st.error(t("食材を1つ以上入力してください。"))
        else:
            with st.spinner(t("レシピを生成しています(最大3分程度かかる場合があります)...")):
                try:
                    recipe = recipe_service.generate_recipe(
                        user_id, ingredient_names, auth_state.locale
                    )
                except AIProviderError as e:
                    st.error(t("レシピの生成に失敗しました: {error}", error=e))
                else:
                    st.success(t("レシピを生成しました。"))
                    recipe_ingredients = recipe_service.get_recipe_ingredients(recipe.recipe_id)
                    ingredient_names_map = recipe_service.get_ingredient_names(recipe_ingredients)
                    render_recipe_card(
                        recipe, recipe_ingredients, ingredient_names_map, key_prefix="new-"
                    )

st.divider()
st.subheader(t("レシピ履歴"))

history = recipe_service.list_recipe_history(user_id)
# 履歴1件ごとに材料・材料名を直列に取得するとDB往復が件数×2回積み上がるため、
# 先に並列で取得してキャッシュに載せておく(材料名は材料一覧に依存するため2段階)。
prefetch(*(lambda r=r: recipe_service.get_recipe_ingredients(r.recipe_id) for r in history))
prefetch(
    *(
        lambda r=r: recipe_service.get_ingredient_names(
            recipe_service.get_recipe_ingredients(r.recipe_id)
        )
        for r in history
    )
)
if not history:
    st.info(t("まだ生成されたレシピがありません。"))
else:
    for recipe in sorted(history, key=lambda r: r.created_at, reverse=True):
        recipe_ingredients = recipe_service.get_recipe_ingredients(recipe.recipe_id)
        ingredient_names_map = recipe_service.get_ingredient_names(recipe_ingredients)

        def delete_recipe(recipe_id: UUID = recipe.recipe_id) -> None:
            recipe_service.delete_recipe(user_id, recipe_id)
            st.success(t("レシピを削除しました。"))
            st.rerun()

        render_recipe_card(
            recipe,
            recipe_ingredients,
            ingredient_names_map,
            key_prefix="history-",
            as_expander=True,
            on_delete=delete_recipe,
        )
