"""Orchestrate vision → normalize → search → LLM stages → persist."""

import json
import logging
import time
import uuid
from typing import Any

from openai import OpenAI
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import models
from app.schemas.ai_stages import DishVisionResult
from app.schemas.analysis import (
    FullDishAnalysis,
    SearchSourceItem,
    WeightSource,
)
from app.services.aggregation_service import aggregate_final
from app.services.analysis_compute import (
    build_ingredient_items,
    calories_per_100g,
    scale_normalized_to_weight,
    scale_ready_meal_price,
    sum_home_base,
    total_calories,
)
from app.services.normalization_service import normalize_vision
from app.services.nutrition_service import estimate_nutrition
from app.services.pricing_service import (
    estimate_home_cooking_cost,
    estimate_ready_meal_price,
)
from app.services.retail_fallbacks import (
    is_bakery_slice_portion_dish,
    is_liquid_portion_dish,
    ready_meal_fallback_rub,
)
from app.services.vision_service import analyze_dish_image
from app.services.web_search_service import gather_all_search_sources
from app.utils.comment_prompt import sanitize_user_comments

logger = logging.getLogger(__name__)

_DEFAULT_ANALYSIS_ASSUMPTIONS = (
    "Калории и цены — ориентир по фото и открытым данным; состав и порция "
    "могут отличаться от реальной подачи.",
    "Цена готового блюда — одна порция в Москве, средний экономический "
    "сегмент (обычные кофейни и сети, не премиум).",
)


def _dt_ms(start: float) -> float:
    """Elapsed milliseconds since start (perf_counter)."""

    return round((time.perf_counter() - start) * 1000.0, 1)


def _audit_row(
    db: Session,
    analysis_id: int,
    step: str,
    payload: Any,
) -> None:
    row = models.AuditTrail(
        analysis_id=analysis_id,
        step=step,
        payload_json=json.dumps(payload, ensure_ascii=False, default=str),
    )
    db.add(row)


def _persist_sources(
    db: Session,
    analysis_id: int,
    sources: list[SearchSourceItem],
) -> None:
    for s in sources:
        db.add(
            models.SearchSource(
                analysis_id=analysis_id,
                kind=s.kind,
                query=s.query,
                url=s.url,
                title=s.title,
                snippet=s.snippet,
            )
        )


def _apply_low_confidence_warning(vision: DishVisionResult) -> None:
    if vision.confidence < 0.5:
        msg = "Низкая уверенность модели в определении блюда."
        if msg not in vision.warnings:
            vision.warnings.append(msg)
    hidden = [i for i in vision.ingredients if not i.visible]
    if hidden:
        msg = "Часть ингредиентов может быть не видна на фото."
        if msg not in vision.warnings:
            vision.warnings.append(msg)


def run_analysis(
    db: Session,
    client: OpenAI,
    image_bytes: bytes,
    user_weight_grams: float | None,
    user_comments: str | None = None,
) -> FullDishAnalysis:
    """Full pipeline for one uploaded image."""

    ucom = sanitize_user_comments(user_comments)
    run_id = uuid.uuid4().hex[:12]
    t_run = time.perf_counter()
    settings = get_settings()
    logger.info(
        "analysis run_id=%s start bytes=%s user_weight_g=%s "
        "user_comments_len=%s",
        run_id,
        len(image_bytes),
        user_weight_grams,
        len(ucom),
    )

    t0 = time.perf_counter()
    vision = analyze_dish_image(
        client,
        image_bytes,
        user_weight_grams,
        ucom,
    )
    _apply_low_confidence_warning(vision)
    logger.info(
        "analysis run_id=%s stage=vision dt_ms=%s dish=%r conf=%.2f "
        "ingredients=%s",
        run_id,
        _dt_ms(t0),
        vision.dish_name,
        vision.confidence,
        len(vision.ingredients),
    )

    t0 = time.perf_counter()
    norm = normalize_vision(client, vision, ucom)
    logger.info(
        "analysis run_id=%s stage=normalize dt_ms=%s dish=%r ing=%s",
        run_id,
        _dt_ms(t0),
        norm.dish_name,
        len(norm.ingredients),
    )

    baseline = norm.estimated_total_weight_g or vision.estimated_total_weight_g
    if baseline <= 0:
        baseline = 250.0
    final_w = user_weight_grams if user_weight_grams else baseline
    t0 = time.perf_counter()
    norm_scaled = scale_normalized_to_weight(norm, baseline, final_w)
    logger.info(
        "analysis run_id=%s stage=weight_scale dt_ms=%s baseline_g=%.1f "
        "final_g=%.1f ing=%s",
        run_id,
        _dt_ms(t0),
        baseline,
        final_w,
        len(norm_scaled.ingredients),
    )

    ing_names = [i.name for i in norm_scaled.ingredients]
    dish = norm_scaled.dish_name or vision.dish_name
    t0 = time.perf_counter()
    sources = gather_all_search_sources(dish, ing_names)
    logger.info(
        "analysis run_id=%s stage=web_search dt_ms=%s sources=%s dish=%r",
        run_id,
        _dt_ms(t0),
        len(sources),
        dish,
    )

    t0 = time.perf_counter()
    nutrition = estimate_nutrition(
        client,
        norm_scaled,
        sources,
        user_weight_grams,
        ucom,
    )
    logger.info(
        "analysis run_id=%s stage=nutrition_llm dt_ms=%s lines=%s "
        "kcal_tot=%.1f",
        run_id,
        _dt_ms(t0),
        len(nutrition.ingredients),
        nutrition.estimated_total_calories,
    )

    t0 = time.perf_counter()
    ready = estimate_ready_meal_price(
        client,
        norm_scaled,
        sources,
        ucom,
        final_w,
        baseline,
        user_weight_grams,
    )
    if ready.estimated_ready_meal_price_rub <= 0:
        fb = ready_meal_fallback_rub(dish)
        ready.estimated_ready_meal_price_rub = fb
        msg = (
            "Цена готового блюда: типичный ориентир по Москве (модель или "
            "выдача не дали устойчивую сумму)."
        )
        if msg not in ready.assumptions:
            ready.assumptions.append(msg)
    logger.info(
        "analysis run_id=%s stage=ready_price_llm dt_ms=%s rub=%.2f",
        run_id,
        _dt_ms(t0),
        ready.estimated_ready_meal_price_rub,
    )

    t0 = time.perf_counter()
    home = estimate_home_cooking_cost(client, nutrition, sources, ucom)
    logger.info(
        "analysis run_id=%s stage=home_cost_llm dt_ms=%s rub=%.2f items=%s",
        run_id,
        _dt_ms(t0),
        home.estimated_home_cooking_cost_rub,
        len(home.ingredient_costs),
    )

    t0 = time.perf_counter()
    items, merge_warnings, price_assumptions = build_ingredient_items(
        norm_scaled,
        nutrition,
        home,
    )
    if is_liquid_portion_dish(dish):
        cup_note = (
            "Готовый напиток: цена как за типичную чашку в кофейне; пересчёт "
            "по граммам жидкости на неё не распространяется."
        )
        if cup_note not in price_assumptions:
            price_assumptions.append(cup_note)
    elif is_bakery_slice_portion_dish(dish):
        if user_weight_grams is not None:
            slice_note = (
                "Выпечка/десерт: при необходимости цена в кафе масштабировалась "
                f"с оценки массы по фото (~{baseline:.0f} г) на ваши "
                f"{final_w:.0f} г; если модель уже дала цену именно за такую "
                "порцию, повторное уменьшение не применялось."
            )
        else:
            slice_note = (
                "Готовая выпечка/десерт: цена в кафе — за типичную порцию; "
                "пересчёт по граммам не применялся (вес не задавался)."
            )
        if slice_note not in price_assumptions:
            price_assumptions.append(slice_note)
    total_k = total_calories(items)
    k100 = calories_per_100g(total_k, final_w)
    base_home = sum_home_base(items)
    home_total = round(base_home * (1.0 + settings.home_cooking_overhead), 2)
    ready_rub = scale_ready_meal_price(
        ready.estimated_ready_meal_price_rub,
        final_w,
        baseline,
        dish,
        user_weight_grams is not None,
        base_home,
    )
    logger.info(
        "analysis run_id=%s stage=compute_merge dt_ms=%s kcal=%.1f "
        "kcal100=%.2f ready_rub=%.2f home_rub=%.2f merge_warn=%s",
        run_id,
        _dt_ms(t0),
        total_k,
        k100,
        ready_rub,
        home_total,
        len(merge_warnings),
    )

    w_src = WeightSource.USER if user_weight_grams else WeightSource.AI
    computed = {
        "dish_name": dish,
        "dish_category": norm_scaled.dish_category,
        "cuisine": norm_scaled.cuisine,
        "confidence": norm_scaled.confidence,
        "estimated_total_weight_g": baseline,
        "user_weight_override_g": user_weight_grams,
        "final_weight_g": final_w,
        "weight_source": w_src.value,
        "ingredients": [i.model_dump() for i in items],
        "calories_per_100g": k100,
        "estimated_total_calories": round(total_k, 2),
        "estimated_ready_meal_price_rub": ready_rub,
        "estimated_home_cooking_cost_rub": home_total,
        "user_comments": ucom,
    }
    t0 = time.perf_counter()
    try:
        merged = aggregate_final(
            client,
            vision,
            norm_scaled,
            nutrition,
            ready,
            home,
            computed,
            ucom,
        )
        logger.info(
            "analysis run_id=%s stage=aggregate_llm dt_ms=%s ok=true",
            run_id,
            _dt_ms(t0),
        )
    except Exception:
        logger.exception(
            "analysis run_id=%s stage=aggregate_llm dt_ms=%s ok=false",
            run_id,
            _dt_ms(t0),
        )
        merged = FullDishAnalysis()
    merged.analysis_id = None
    merged.user_comments = ucom
    merged.dish_name = dish
    merged.dish_category = norm_scaled.dish_category
    merged.cuisine = norm_scaled.cuisine
    merged.confidence = norm_scaled.confidence
    merged.estimated_total_weight_g = baseline
    merged.user_weight_override_g = user_weight_grams
    merged.final_weight_g = final_w
    merged.weight_source = w_src
    merged.ingredients = items
    merged.calories_per_100g = k100
    merged.estimated_total_calories = round(total_k, 2)
    merged.estimated_ready_meal_price_rub = ready_rub
    merged.estimated_home_cooking_cost_rub = home_total
    all_assumptions = (
        vision.assumptions
        + norm_scaled.assumptions
        + nutrition.assumptions
        + ready.assumptions
        + home.assumptions
        + price_assumptions
        + merged.assumptions
    )
    all_warnings = (
        vision.warnings
        + norm_scaled.warnings
        + nutrition.warnings
        + ready.warnings
        + home.warnings
        + merge_warnings
        + merged.warnings
    )
    merged.assumptions = list(dict.fromkeys(all_assumptions))
    if not merged.assumptions:
        merged.assumptions = list(_DEFAULT_ANALYSIS_ASSUMPTIONS)
    merged.warnings = list(dict.fromkeys(all_warnings))
    merged.search_sources = sources

    t0 = time.perf_counter()
    row = models.Analysis(
        dish_name=dish,
        user_comments=ucom,
        result_json=merged.model_dump_json(),
    )
    db.add(row)
    db.flush()
    merged.analysis_id = row.id
    logger.info(
        "analysis run_id=%s stage=db_analysis_row dt_ms=%s analysis_id=%s",
        run_id,
        _dt_ms(t0),
        row.id,
    )

    t0 = time.perf_counter()
    _persist_sources(db, row.id, sources)
    logger.info(
        "analysis run_id=%s stage=db_sources dt_ms=%s rows=%s",
        run_id,
        _dt_ms(t0),
        len(sources),
    )

    t0 = time.perf_counter()
    _audit_row(db, row.id, "vision", vision.model_dump())
    _audit_row(db, row.id, "normalized", norm_scaled.model_dump())
    _audit_row(db, row.id, "nutrition", nutrition.model_dump())
    _audit_row(db, row.id, "ready_price", ready.model_dump())
    _audit_row(db, row.id, "home_cost", home.model_dump())
    logger.info(
        "analysis run_id=%s stage=db_audit dt_ms=%s steps=5",
        run_id,
        _dt_ms(t0),
    )

    t0 = time.perf_counter()
    db.commit()
    db.refresh(row)
    merged.analysis_id = row.id
    logger.info(
        "analysis run_id=%s stage=db_commit dt_ms=%s analysis_id=%s "
        "total_dt_ms=%s",
        run_id,
        _dt_ms(t0),
        row.id,
        _dt_ms(t_run),
    )
    return merged
