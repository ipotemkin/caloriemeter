"""Nutrition estimation via Prompt C."""

import json
import logging

from openai import OpenAI

from app.core.config import get_settings
from app.schemas.ai_stages import NormalizedDishResult, NutritionLLMResult
from app.schemas.analysis import SearchSourceItem
from app.services import prompts
from app.services.llm_gateway import complete_json_text, parse_model
from app.utils.comment_prompt import user_comments_prompt_block

logger = logging.getLogger(__name__)


def estimate_nutrition(
    client: OpenAI,
    normalized: NormalizedDishResult,
    sources: list[SearchSourceItem],
    user_weight_g: float | None,
    user_comments: str = "",
) -> NutritionLLMResult:
    """Run Prompt C with nutrition-tagged search hits."""

    settings = get_settings()
    nutr = [s for s in sources if s.kind == "nutrition"]
    logger.debug(
        "nutrition prompt_c model=%s hits=%s dish=%r",
        settings.openai_model_reasoning,
        len(nutr),
        normalized.dish_name,
    )
    norm_payload = normalized.model_dump()
    if user_weight_g is not None:
        norm_payload["user_weight_override_g"] = user_weight_g
    user = prompts.NUTRITION_USER.format(
        user_comments_block=user_comments_prompt_block(user_comments),
        normalized_result_json=json.dumps(norm_payload, ensure_ascii=False),
        nutrition_sources_json=json.dumps(
            [h.model_dump() for h in nutr],
            ensure_ascii=False,
        ),
    )
    raw = complete_json_text(
        client,
        settings.openai_model_reasoning,
        prompts.NUTRITION_SYSTEM,
        user,
    )
    return parse_model(raw, NutritionLLMResult)
