"""Ready meal and home cooking price estimates (Prompts D and E)."""

import json
import logging

from openai import OpenAI

from app.core.config import get_settings
from app.schemas.ai_stages import (
    HomeCookingPriceLLMResult,
    NutritionLLMResult,
    NormalizedDishResult,
    ReadyMealPriceLLMResult,
)
from app.schemas.analysis import SearchSourceItem
from app.services import prompts
from app.services.llm_gateway import complete_json_text, parse_model
from app.utils.comment_prompt import user_comments_prompt_block

logger = logging.getLogger(__name__)


def _portion_pricing_instruction(
    final_g: float,
    baseline_g: float,
    user_weight_g: float | None,
) -> str:
    """Tell Prompt D which mass the café price must match."""

    if user_weight_g is not None:
        return (
            f"Пользователь задал массу порции **{final_g:.0f} г**. Верни "
            f"estimated_ready_meal_price_rub как типичную цену **готового "
            f"блюда такой массы** в Москве (средний сегмент), а не цену "
            f"целого торта/рулета другого веса. Оценка массы по фото (справка "
            f"для контекста): ~{baseline_g:.0f} г."
        )
    return (
        f"Оцени цену одной типичной порции в заведении; ориентир массы по "
        f"данным блюда: ~{baseline_g:.0f} г."
    )


def estimate_ready_meal_price(
    client: OpenAI,
    normalized: NormalizedDishResult,
    sources: list[SearchSourceItem],
    user_comments: str = "",
    final_portion_g: float = 0.0,
    ai_estimate_weight_g: float = 0.0,
    user_weight_g: float | None = None,
) -> ReadyMealPriceLLMResult:
    """Run Prompt D."""

    settings = get_settings()
    ready_hits = [s for s in sources if s.kind == "ready_meal"]
    logger.debug(
        "pricing prompt_d model=%s hits=%s dish=%r",
        settings.openai_model_reasoning,
        len(ready_hits),
        normalized.dish_name,
    )
    portion_line = _portion_pricing_instruction(
        final_portion_g,
        ai_estimate_weight_g,
        user_weight_g,
    )
    user = prompts.READY_PRICE_USER.format(
        portion_pricing_instruction=portion_line,
        user_comments_block=user_comments_prompt_block(user_comments),
        normalized_result_json=normalized.model_dump_json(),
        ready_meal_price_sources_json=json.dumps(
            [h.model_dump() for h in ready_hits],
            ensure_ascii=False,
        ),
    )
    raw = complete_json_text(
        client,
        settings.openai_model_reasoning,
        prompts.READY_PRICE_SYSTEM,
        user,
    )
    return parse_model(raw, ReadyMealPriceLLMResult)


def estimate_home_cooking_cost(
    client: OpenAI,
    nutrition: NutritionLLMResult,
    sources: list[SearchSourceItem],
    user_comments: str = "",
) -> HomeCookingPriceLLMResult:
    """Run Prompt E."""

    settings = get_settings()
    ing_hits = [s for s in sources if s.kind == "ingredient_price"]
    logger.debug(
        "pricing prompt_e model=%s hits=%s ing_lines=%s",
        settings.openai_model_reasoning,
        len(ing_hits),
        len(nutrition.ingredients),
    )
    names_line = "\n".join(
        f"- {row.name} (≈ {row.weight_g:.0f} г)"
        for row in nutrition.ingredients
    )
    user = prompts.HOME_COST_USER.format(
        user_comments_block=user_comments_prompt_block(user_comments),
        nutrition_result_json=nutrition.model_dump_json(),
        ingredient_names_line=names_line,
        ingredient_price_sources_json=json.dumps(
            [h.model_dump() for h in ing_hits],
            ensure_ascii=False,
        ),
    )
    raw = complete_json_text(
        client,
        settings.openai_model_reasoning,
        prompts.HOME_COST_SYSTEM,
        user,
    )
    return parse_model(raw, HomeCookingPriceLLMResult)
