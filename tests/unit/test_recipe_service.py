"""RecipeService.generate_recipeのテスト。"""

from __future__ import annotations

from uuid import UUID, uuid4

from health_intelligence.ai.fake_provider import FakeAIProvider
from health_intelligence.ai.gemini_provider import _build_recipe_prompt
from health_intelligence.ai.schemas import GeneratedRecipe, GeneratedRecipeIngredient, RecipeInput
from health_intelligence.domain.enums import Locale
from health_intelligence.domain.models import Ingredient, Recipe, RecipeIngredient
from health_intelligence.repositories.errors import DuplicateKeyError
from health_intelligence.services.recipe_service import RecipeService


class _FakeIngredientRepository:
    def __init__(self) -> None:
        self.items: dict[UUID, Ingredient] = {}

    def get_by_name(self, name: str) -> Ingredient | None:
        return next((i for i in self.items.values() if i.name.lower() == name.lower()), None)

    def add(self, ingredient: Ingredient) -> None:
        self.items[ingredient.ingredient_id] = ingredient


class _FakeRecipeRepository:
    def __init__(self) -> None:
        self.items: list[Recipe] = []

    def add(self, recipe: Recipe) -> None:
        self.items.append(recipe)


class _FakeRecipeIngredientRepository:
    """主キー(recipe_id, ingredient_id)の重複を実DBと同様に拒否する。"""

    def __init__(self) -> None:
        self.items: dict[tuple[UUID, UUID], RecipeIngredient] = {}

    def add(self, recipe_ingredient: RecipeIngredient) -> None:
        key = (recipe_ingredient.recipe_id, recipe_ingredient.ingredient_id)
        if key in self.items:
            raise AssertionError(f"duplicate primary key: {key}")
        self.items[key] = recipe_ingredient


def _generated(*ingredients: GeneratedRecipeIngredient) -> GeneratedRecipe:
    return GeneratedRecipe(
        title="鶏の照り焼き",
        instructions="焼く",
        ingredients=list(ingredients),
        total_calories=500.0,
        protein_g=30.0,
        fat_g=20.0,
        carbohydrate_g=40.0,
    )


def test_generate_recipe_merges_duplicate_ingredients(make_fake_uow_factory) -> None:
    ingredients = _FakeIngredientRepository()
    recipe_ingredients = _FakeRecipeIngredientRepository()
    uow_factory = make_fake_uow_factory(
        ingredients=ingredients,
        recipes=_FakeRecipeRepository(),
        recipe_ingredients=recipe_ingredients,
    )
    ai_provider = FakeAIProvider(
        fixed_recipe=_generated(
            GeneratedRecipeIngredient(name="鶏もも肉", amount=200, unit="g"),
            GeneratedRecipeIngredient(name="塩", amount=1, unit="g"),
            GeneratedRecipeIngredient(name=" 塩 ", amount=2, unit="g"),
            GeneratedRecipeIngredient(name="Soy Sauce", amount=1, unit="大さじ"),
            GeneratedRecipeIngredient(name="soy sauce", amount=1, unit="少々"),
        )
    )
    service = RecipeService(uow_factory, ai_provider)

    recipe = service.generate_recipe(uuid4(), ["鶏もも肉"])

    saved = {
        ingredients.items[ri.ingredient_id].name: (ri.amount, ri.unit)
        for ri in recipe_ingredients.items.values()
        if ri.recipe_id == recipe.recipe_id
    }
    assert saved == {
        "鶏もも肉": (200, "g"),
        "塩": (3, "g"),
        "Soy Sauce": (1, "大さじ"),
    }
    assert len(ingredients.items) == 3


class _RacingIngredientRepository(_FakeIngredientRepository):
    """`get_by_name`の直後に別リクエストが同名の食材を登録した状況を再現する。

    最初の`add`で、先に登録された食材(`winner`)をマスタへ入れたうえで
    実DBの一意制約違反と同様に`DuplicateKeyError`を送出する。
    """

    def __init__(self, winner: Ingredient) -> None:
        super().__init__()
        self._winner: Ingredient | None = winner

    def add(self, ingredient: Ingredient) -> None:
        if self._winner is not None:
            self.items[self._winner.ingredient_id] = self._winner
            self._winner = None
        if self.get_by_name(ingredient.name) is not None:
            raise DuplicateKeyError(ingredient.name)
        super().add(ingredient)


def test_generate_recipe_reuses_ingredient_created_concurrently(make_fake_uow_factory) -> None:
    winner = Ingredient(ingredient_id=uuid4(), name="鶏もも肉")
    ingredients = _RacingIngredientRepository(winner)
    recipe_ingredients = _FakeRecipeIngredientRepository()
    uow_factory = make_fake_uow_factory(
        ingredients=ingredients,
        recipes=_FakeRecipeRepository(),
        recipe_ingredients=recipe_ingredients,
    )
    ai_provider = FakeAIProvider(
        fixed_recipe=_generated(GeneratedRecipeIngredient(name="鶏もも肉", amount=200, unit="g"))
    )
    service = RecipeService(uow_factory, ai_provider)

    recipe = service.generate_recipe(uuid4(), ["鶏もも肉"])

    assert [ri.ingredient_id for ri in recipe_ingredients.items.values()] == [winner.ingredient_id]
    assert recipe_ingredients.items[(recipe.recipe_id, winner.ingredient_id)].amount == 200
    assert list(ingredients.items) == [winner.ingredient_id]


def test_generate_recipe_uses_locale_and_caches_per_locale(make_fake_uow_factory) -> None:
    uow_factory = make_fake_uow_factory(
        ingredients=_FakeIngredientRepository(),
        recipes=_FakeRecipeRepository(),
        recipe_ingredients=_FakeRecipeIngredientRepository(),
    )
    ai_provider = FakeAIProvider()
    service = RecipeService(uow_factory, ai_provider)

    ja = service.generate_recipe(uuid4(), ["Egg"])
    en = service.generate_recipe(uuid4(), ["Egg"], Locale.EN)
    en_again = service.generate_recipe(uuid4(), ["Egg"], Locale.EN)

    assert ja.title == "Eggのごま醤油蒸し"
    assert en.title == "Steamed Egg with soy and sesame"
    assert en_again.title == en.title
    # 同じ食材でも言語が違えば別キャッシュ(AI呼び出しは言語ごとに1回)
    assert ai_provider.call_count == 2


def test_build_recipe_prompt_requests_ui_language() -> None:
    ja_prompt = _build_recipe_prompt(RecipeInput(ingredient_names=["卵"]))
    en_prompt = _build_recipe_prompt(RecipeInput(ingredient_names=["Egg"], locale=Locale.EN))

    assert "日本語で提案" in ja_prompt
    assert "英語で提案" in en_prompt


def test_build_recipe_prompt_asks_for_concrete_amounts_and_steps() -> None:
    prompt = _build_recipe_prompt(RecipeInput(ingredient_names=["イカ", "キャベツ"]))

    for phrase in ("イカ, キャベツ", "1人分", "調味料", "600W", "加熱時間", "中心まで火が通った"):
        assert phrase in prompt


def test_generated_recipe_schema_describes_every_field_to_the_ai() -> None:
    for model in (GeneratedRecipe, GeneratedRecipeIngredient):
        assert all(f.description for f in model.model_fields.values())


def test_sample_recipe_depends_on_ingredients() -> None:
    provider = FakeAIProvider()
    squid = provider.generate_recipe(RecipeInput(ingredient_names=["イカ", "キャベツ"]))
    chicken = provider.generate_recipe(RecipeInput(ingredient_names=["鶏むね肉", "にんじん"]))

    assert [(i.name, i.amount, i.unit) for i in squid.ingredients][:2] == [
        ("イカ", 100, "g"),
        ("キャベツ", 100, "g"),
    ]
    assert all(i.unit != "人前" and i.amount > 0 for i in squid.ingredients)
    assert "600W" in squid.instructions and "中心まで火が通った" in squid.instructions
    assert squid.instructions != chicken.instructions
    assert squid.total_calories != chicken.total_calories
    macros = squid.protein_g * 4 + squid.fat_g * 9 + squid.carbohydrate_g * 4
    assert abs(squid.total_calories - macros) < 2


def test_sample_recipe_is_english_for_english_ui() -> None:
    recipe = FakeAIProvider().generate_recipe(
        RecipeInput(ingredient_names=["Chicken", "Cabbage"], locale=Locale.EN)
    )

    text = recipe.title + recipe.instructions + "".join(i.name + i.unit for i in recipe.ingredients)
    assert text.isascii()
