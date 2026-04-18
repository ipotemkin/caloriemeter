"""Final merge Prompt F."""

import json
import logging

from openai import OpenAI

from app.core.config import get_settings
from app.schemas.ai_stages import (
    DishVisionResult,
    HomeCookingPriceLLMResult,
    NormalizedDishResult,
    NutritionLLMResult,
    ReadyMealPriceLLMResult,
)
from app.schemas.analysis import FullDishAnalysis
from app.services import prompts
from app.services.llm_gateway import complete_json_text, parse_model
from app.utils.comment_prompt import user_comments_prompt_block

logger = logging.getLogger(__name__)


def aggregate_final(
    client: OpenAI,
    vision: DishVisionResult,
    normalized: NormalizedDishResult,
    nutrition: NutritionLLMResult,
    ready: ReadyMealPriceLLMResult,
    home: HomeCookingPriceLLMResult,
    computed_summary: dict,
    user_comments: str = "",
) -> FullDishAnalysis:
    """Run Prompt F and parse FullDishAnalysis."""

    settings = get_settings()
    logger.debug(
        "aggregate prompt_f model=%s",
        settings.openai_model_reasoning,
    )
    user = prompts.FINAL_AGG_USER.format(
        vision_json=vision.model_dump_json(),
        normalized_json=normalized.model_dump_json(),
        nutrition_json=nutrition.model_dump_json(),
        ready_price_json=ready.model_dump_json(),
        home_cost_json=home.model_dump_json(),
        computed_summary_json=json.dumps(
            computed_summary,
            ensure_ascii=False,
        ),
        user_comments_block=user_comments_prompt_block(user_comments),
    )
    raw = complete_json_text(
        client,
        settings.openai_model_reasoning,
        prompts.FINAL_AGG_SYSTEM,
        user,
    )
    return parse_model(raw, FullDishAnalysis)
