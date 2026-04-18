"""Versioned JSON API."""

import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.analysis import RecalculateRequest, RecalculateResponse
from app.services.analysis_compute import recalculate_from_request
from app.services.analysis_service import run_analysis
from app.services.openai_client import create_openai_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["api-v1"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness probe."""

    return {"status": "ok"}


@router.post("/analyze")
async def analyze(
    image: UploadFile = File(...),
    user_weight_grams: str | None = Form(None),
    user_comments: str | None = Form(None),
    db: Session = Depends(get_db),
) -> dict:
    """Analyze dish image; optional user weight in grams."""

    data = await image.read()
    logger.info(
        "api analyze content_type=%r filename=%r bytes=%s",
        image.content_type,
        image.filename,
        len(data),
    )
    if not data:
        logger.warning("api analyze rejected: empty image")
        raise HTTPException(status_code=400, detail="Empty image")
    uw: float | None = None
    if user_weight_grams not in (None, ""):
        try:
            uw = float(user_weight_grams)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="user_weight_grams must be a number",
            ) from exc
    client = create_openai_client()
    result = run_analysis(db, client, data, uw, user_comments)
    logger.info(
        "api analyze done analysis_id=%s dish=%r kcal=%.1f",
        result.analysis_id,
        result.dish_name,
        result.estimated_total_calories,
    )
    return result.model_dump(mode="json")


@router.post("/recalculate")
def recalculate(
    body: RecalculateRequest,
) -> dict:
    """Recalculate calories and prices for a new weight."""

    logger.info(
        "api recalculate dish=%r new_weight_g=%.1f prev_g=%.1f",
        body.dish_name,
        body.user_weight_grams,
        body.previous_final_weight_g,
    )
    out: RecalculateResponse = recalculate_from_request(body)
    logger.info(
        "api recalculate done kcal=%.1f ready_rub=%.2f",
        out.estimated_total_calories,
        out.estimated_ready_meal_price_rub,
    )
    return out.model_dump(mode="json")
