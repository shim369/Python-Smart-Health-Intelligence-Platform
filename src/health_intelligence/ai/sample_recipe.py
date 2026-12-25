"""`AI_PROVIDER=fake`のときに返す見本レシピ。

AIは使わず、食材名から食材の種類を判定し、種類ごとに決めた1人分の分量・
切り方・加熱時間・栄養の目安を組み合わせる。画面の流れを確認するための
見本で、実際のレシピとしての味や栄養の正確さは保証しない。
"""

from __future__ import annotations

from dataclasses import dataclass

from health_intelligence.ai.schemas import (
    GeneratedRecipe,
    GeneratedRecipeIngredient,
    RecipeInput,
)
from health_intelligence.domain.enums import Locale


@dataclass(frozen=True)
class _FoodType:
    keywords: tuple[str, ...]
    grams: int
    """1人分の分量(g)。"""
    per_100g: tuple[float, float, float]
    """100gあたりのタンパク質・脂質・炭水化物(g)の目安。"""
    minutes: int
    """600Wでの加熱時間の目安(分)。"""
    prep_ja: str
    prep_en: str


# 上から順に判定する(「鶏卵」を肉、「大根おろし」を葉物と取り違えない並び)。
_FOOD_TYPES = (
    _FoodType(
        ("卵", "たまご", "玉子", "egg"),
        50,
        (12.0, 10.0, 0.5),
        1,
        "割りほぐす",
        "beat well",
    ),
    _FoodType(
        ("豆腐", "厚揚げ", "tofu"),
        150,
        (7.0, 4.5, 1.5),
        2,
        "2cm角に切り、水気をふく",
        "cut into 2 cm cubes and pat dry",
    ),
    _FoodType(
        ("いか", "イカ", "たこ", "タコ", "えび", "エビ", "海老", "squid", "octopus", "shrimp"),
        100,
        (18.0, 0.8, 0.3),
        2,
        "下処理をして1cm幅に切り、水気をふく",
        "clean, cut into 1 cm pieces and pat dry",
    ),
    _FoodType(
        ("鮭", "サケ", "さば", "サバ", "鯖", "たら", "タラ", "鱈", "ぶり", "魚")
        + ("salmon", "mackerel", "cod", "fish"),
        100,
        (20.0, 8.0, 0.2),
        3,
        "骨を除いて一口大に切り、水気をふく",
        "remove bones, cut into bite-size pieces and pat dry",
    ),
    _FoodType(
        ("肉", "鶏", "豚", "牛", "ささみ", "chicken", "pork", "beef", "turkey"),
        100,
        (20.0, 9.0, 0.1),
        4,
        "小さめの一口大の薄切りにする",
        "slice thinly into small bite-size pieces",
    ),
    _FoodType(
        ("じゃがいも", "さつまいも", "かぼちゃ", "里芋", "potato", "pumpkin"),
        100,
        (1.7, 0.1, 20.0),
        3,
        "1cm角に切り、水にさらして水気を切る",
        "cut into 1 cm cubes, rinse and drain",
    ),
    _FoodType(
        ("にんじん", "人参", "大根", "ごぼう", "れんこん", "玉ねぎ", "たまねぎ")
        + ("carrot", "radish", "onion"),
        50,
        (0.8, 0.1, 8.5),
        2,
        "薄切りにする",
        "slice thinly",
    ),
    _FoodType(
        ("きのこ", "しめじ", "えのき", "しいたけ", "椎茸", "まいたけ", "mushroom"),
        50,
        (2.7, 0.4, 5.0),
        1,
        "石づきを取ってほぐす",
        "trim and separate",
    ),
)
_OTHER = _FoodType(
    (), 100, (1.8, 0.2, 5.0), 2, "食べやすい大きさに切る", "cut into bite-size pieces"
)

# (日本語名, 英語名, 分量, 日本語の単位, 英語の単位, タンパク質, 脂質, 炭水化物)
_SEASONINGS = (
    ("しょうゆ", "Soy sauce", 2.0, "小さじ", "tsp", 0.9, 0.0, 1.0),
    ("酒", "Sake", 1.0, "大さじ", "tbsp", 0.1, 0.0, 0.7),
    ("ごま油", "Sesame oil", 1.0, "小さじ", "tsp", 0.0, 4.0, 0.0),
)


_LOOKALIKES = ("eggplant", "牛乳", "たらこ")
"""キーワードを含むが、その種類ではない食材。"""


def _food_type(name: str) -> _FoodType:
    lowered = name.lower()
    if any(word in lowered for word in _LOOKALIKES):
        return _OTHER
    return next((f for f in _FOOD_TYPES if any(k in lowered for k in f.keywords)), _OTHER)


def build_sample_recipe(recipe_input: RecipeInput) -> GeneratedRecipe:
    """入力食材ごとの分量・切り方・加熱時間を組み合わせた1人分の見本レシピを返す。"""
    en = recipe_input.locale == Locale.EN
    # 調味料として別に加えるものは、主役の食材として100gずつ使わない
    seasoning_names = {name.lower() for s in _SEASONINGS for name in s[:2]}
    names = [n for n in recipe_input.ingredient_names if n.lower() not in seasoning_names]
    names = names or recipe_input.ingredient_names[:1]
    foods = [(name, _food_type(name)) for name in names]
    minutes = sum(food.minutes for _, food in foods)

    ingredients = [
        GeneratedRecipeIngredient(name=name, amount=food.grams, unit="g") for name, food in foods
    ]
    ingredients += [
        GeneratedRecipeIngredient(name=s[1] if en else s[0], amount=s[2], unit=s[4] if en else s[3])
        for s in _SEASONINGS
    ]

    if en:
        title = f"Steamed {' and '.join(names[:2])} with soy and sesame"
        steps = [
            *(f"{name}: {food.prep_en}." for name, food in foods),
            "Put everything in a microwave-safe dish, add the soy sauce and sake, and mix.",
            f"Cover loosely with wrap and microwave at 600 W for about {minutes} minutes, "
            "stirring halfway through.",
            "Check that the center is cooked through. If not, heat 30 seconds at a time.",
            "Rest for 1 minute, then mix in the sesame oil.",
        ]
    else:
        title = f"{'と'.join(names[:2])}のごま醤油蒸し"
        steps = [
            *(f"{name}は{food.prep_ja}。" for name, food in foods),
            "耐熱皿にすべて入れ、しょうゆと酒を加えて混ぜる。",
            f"ふんわりラップをかけ、600Wで約{minutes}分加熱する。途中で一度取り出して混ぜる。",
            "中心まで火が通ったか確かめ、足りなければ30秒ずつ追加で加熱する。",
            "ラップをしたまま1分おき、ごま油を加えて混ぜる。",
        ]

    protein = sum(f.grams * f.per_100g[0] / 100 for _, f in foods) + sum(s[5] for s in _SEASONINGS)
    fat = sum(f.grams * f.per_100g[1] / 100 for _, f in foods) + sum(s[6] for s in _SEASONINGS)
    carbohydrate = sum(f.grams * f.per_100g[2] / 100 for _, f in foods) + sum(
        s[7] for s in _SEASONINGS
    )
    return GeneratedRecipe(
        title=title,
        instructions="\n".join(f"{i}. {step}" for i, step in enumerate(steps, 1)),
        ingredients=ingredients,
        total_calories=round(protein * 4 + fat * 9 + carbohydrate * 4),
        protein_g=round(protein, 1),
        fat_g=round(fat, 1),
        carbohydrate_g=round(carbohydrate, 1),
    )
