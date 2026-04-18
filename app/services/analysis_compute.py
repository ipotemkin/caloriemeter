"""Deterministic nutrition and price calculations."""

from app.core.config import get_settings
from app.schemas.ai_stages import (
    HomeCookingPriceLLMResult,
    NormalizedDishResult,
    NutritionLLMResult,
)
from app.schemas.analysis import (
    IngredientItem,
    RecalculateRequest,
    RecalculateResponse,
    WeightSource,
)
from app.services.retail_fallbacks import (
    ingredient_portion_cost_fallback,
    is_bakery_slice_portion_dish,
    is_liquid_portion_dish,
)


def scale_normalized_to_weight(
    norm: NormalizedDishResult,
    baseline_g: float,
    target_g: float,
) -> NormalizedDishResult:
    """Scale ingredient grams to match target total weight."""

    if baseline_g <= 0 or target_g <= 0:
        return norm
    ratio = target_g / baseline_g
    out = norm.model_copy(deep=True)
    for ing in out.ingredients:
        ing.weight_g = round(ing.weight_g * ratio, 2)
    out.estimated_total_weight_g = round(target_g, 2)
    return out


def _nutrition_by_name(nutrition: NutritionLLMResult) -> dict[str, float]:
    m: dict[str, float] = {}
    for row in nutrition.ingredients:
        m[row.name.lower()] = row.kcal_per_100g
    return m


def _home_cost_by_name(home: HomeCookingPriceLLMResult) -> dict[str, float]:
    m: dict[str, float] = {}
    for row in home.ingredient_costs:
        m[row.name.lower()] = row.cost_rub
    return m


def _cost_from_map_exact(key: str, cost_map: dict[str, float]) -> float:
    return float(cost_map.get(key, 0.0))


def _cost_from_map_fuzzy(key: str, cost_map: dict[str, float]) -> float:
    best = 0.0
    for ck, val in cost_map.items():
        if val <= 0:
            continue
        if key in ck or ck in key:
            best = max(best, val)
    return best


def _resolve_home_line_cost(
    display_name: str,
    weight_g: float,
    cost_map: dict[str, float],
) -> tuple[float, str]:
    """Pick LLM cost with fuzzy name match, else retail fallback."""

    key = display_name.lower().strip()
    exact = _cost_from_map_exact(key, cost_map)
    if exact > 0:
        return exact, "llm_exact"
    fuzzy = _cost_from_map_fuzzy(key, cost_map)
    if fuzzy > 0:
        return fuzzy, "llm_fuzzy"
    return ingredient_portion_cost_fallback(display_name, weight_g), "fallback"


def build_ingredient_items(
    norm: NormalizedDishResult,
    nutrition: NutritionLLMResult,
    home: HomeCookingPriceLLMResult,
) -> tuple[list[IngredientItem], list[str], list[str]]:
    """Merge normalized weights with LLM kcal and home costs."""

    kcal_map = _nutrition_by_name(nutrition)
    cost_map = _home_cost_by_name(home)
    warnings: list[str] = []
    price_assumptions: list[str] = []
    items: list[IngredientItem] = []
    used_fallback = False
    used_fuzzy = False
    for ing in norm.ingredients:
        key = ing.name.lower()
        k100 = kcal_map.get(key)
        if k100 is None:
            k100 = 120.0
            warnings.append(
                f"Калорийность для «{ing.name}» оценена грубо (мало данных)."
            )
        cost, src = _resolve_home_line_cost(ing.name, ing.weight_g, cost_map)
        if src == "fallback":
            used_fallback = True
        elif src == "llm_fuzzy":
            used_fuzzy = True
        w = ing.weight_g
        kcal = round(w / 100.0 * k100, 2)
        items.append(
            IngredientItem(
                name=ing.name,
                weight_g=w,
                kcal_per_100g=k100,
                estimated_calories=kcal,
                home_cost_rub=round(cost, 2),
                notes=ing.notes,
            )
        )
    if used_fallback:
        price_assumptions.append(
            "Часть цен ингредиентов дана типичными значениями розницы "
            "Москвы (масс-маркет), если модель вернула 0 или имена не "
            "совпали с поиском."
        )
    elif used_fuzzy:
        price_assumptions.append(
            "Стоимость части ингредиентов сопоставлена по частичному "
            "совпадению имён с ответом модели."
        )
    return items, warnings, price_assumptions


def sum_home_base(items: list[IngredientItem]) -> float:
    """Sum ingredient retail costs before overhead."""

    return float(sum(i.home_cost_rub for i in items))


def total_calories(items: list[IngredientItem]) -> float:
    """Sum kcal from line items."""

    return float(sum(i.estimated_calories for i in items))


def calories_per_100g(total_kcal: float, final_g: float) -> float:
    """kcal per 100g from totals."""

    if final_g <= 0:
        return 0.0
    return round(total_kcal / final_g * 100.0, 2)


def scale_ready_meal_price(
    price_rub: float,
    final_g: float,
    baseline_g: float,
    dish_name: str = "",
    user_set_weight: bool = False,
    home_ingredient_base_rub: float | None = None,
) -> float:
    """Scale venue price when user portion mass differs from AI estimate.

    Drinks: never scale. Выпечка + вес пользователя: масштабируем только если \
    это похоже на «цена за целое изделие»; иначе оставляем ответ модели \
    (она уже могла дать цену за порцию 150 г).
    """

    if price_rub <= 0:
        return round(price_rub, 2)
    if baseline_g <= 0:
        return round(price_rub, 2)
    factor = final_g / baseline_g
    if dish_name and is_liquid_portion_dish(dish_name):
        return round(price_rub, 2)
    if dish_name and is_bakery_slice_portion_dish(dish_name):
        if user_set_weight:
            scaled = round(price_rub * factor, 2)
            if _bakery_skip_downscale(price_rub, scaled, home_ingredient_base_rub):
                return round(price_rub, 2)
            return scaled
        return round(price_rub, 2)
    return round(price_rub * factor, 2)


def _bakery_skip_downscale(
    price_rub: float,
    scaled: float,
    _home_base: float | None,
) -> bool:
    """True if linear downscale likely wrong (model already gave slice price)."""

    if scaled >= 85:
        return False
    if price_rub >= 420:
        return False
    if price_rub <= scaled * 1.4:
        return False
    return True


def recalculate_from_request(req: RecalculateRequest) -> RecalculateResponse:
    """Recompute without vision or web search."""

    settings = get_settings()
    prev = req.previous_final_weight_g
    ratio = req.user_weight_grams / prev if prev > 0 else 1.0
    ings: list[IngredientItem] = []
    for row in req.ingredients:
        w = round(row.weight_g * ratio, 2)
        kcal = round(w / 100.0 * row.kcal_per_100g, 2)
        cost = round(row.home_cost_rub * ratio, 2)
        ings.append(
            IngredientItem(
                name=row.name,
                weight_g=w,
                kcal_per_100g=row.kcal_per_100g,
                estimated_calories=kcal,
                home_cost_rub=cost,
            )
        )
    total_k = total_calories(ings)
    fw = req.user_weight_grams
    k100 = calories_per_100g(total_k, fw)
    base = sum_home_base(ings)
    home_total = round(base * (1.0 + settings.home_cooking_overhead), 2)
    ready = scale_ready_meal_price(
        req.previous_ready_meal_price_rub,
        fw,
        prev,
        req.dish_name,
        True,
        base,
    )
    return RecalculateResponse(
        dish_name=req.dish_name,
        final_weight_g=fw,
        user_weight_override_g=fw,
        weight_source=WeightSource.USER,
        ingredients=ings,
        calories_per_100g=k100,
        estimated_total_calories=round(total_k, 2),
        estimated_ready_meal_price_rub=ready,
        estimated_home_cooking_cost_rub=home_total,
        assumptions=["Пересчёт по весу пользователя без нового анализа фото."],
        warnings=[],
    )
