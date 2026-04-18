"""Normalize vision output (Prompt B)."""

import logging

from openai import OpenAI

from app.core.config import get_settings
from app.schemas.ai_stages import DishVisionResult, NormalizedDishResult
from app.services import prompts
from app.services.llm_gateway import complete_json_text, parse_model
from app.utils.comment_prompt import user_comments_prompt_block

logger = logging.getLogger(__name__)


def normalize_vision(
    client: OpenAI,
    vision: DishVisionResult,
    user_comments: str = "",
) -> NormalizedDishResult:
    """Run Prompt B."""

    settings = get_settings()
    logger.debug(
        "normalize prompt_b model=%s vision_dish=%r",
        settings.openai_model_reasoning,
        vision.dish_name,
    )
    payload = vision.model_dump_json()
    user = prompts.NORMALIZE_USER.format(
        user_comments_block=user_comments_prompt_block(user_comments),
        vision_result_json=payload,
    )
    raw = complete_json_text(
        client,
        settings.openai_model_reasoning,
        prompts.NORMALIZE_SYSTEM,
        user,
    )
    return parse_model(raw, NormalizedDishResult)
