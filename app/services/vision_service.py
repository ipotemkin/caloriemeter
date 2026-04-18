"""Vision analysis via multimodal model."""

import json
import logging

from openai import OpenAI

from app.core.config import get_settings
from app.schemas.ai_stages import DishVisionResult
from app.services import prompts
from app.utils.comment_prompt import user_comments_prompt_block
from app.services.llm_gateway import complete_json_vision, parse_model

logger = logging.getLogger(__name__)


def analyze_dish_image(
    client: OpenAI,
    image_bytes: bytes,
    user_weight_grams: float | None,
    user_comments: str = "",
) -> DishVisionResult:
    """Run Prompt A on the uploaded image."""

    settings = get_settings()
    logger.debug(
        "vision prompt_a model=%s bytes=%s",
        settings.openai_model_vision,
        len(image_bytes),
    )
    uw = json.dumps(user_weight_grams)
    user = prompts.VISION_USER.format(
        user_weight=uw,
        user_comments_block=user_comments_prompt_block(user_comments),
    )
    raw = complete_json_vision(
        client,
        settings.openai_model_vision,
        prompts.VISION_SYSTEM,
        user,
        image_bytes,
    )
    return parse_model(raw, DishVisionResult)
