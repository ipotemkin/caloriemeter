"""Server-rendered pages."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models
from app.db.session import get_db
from app.schemas.analysis import (
    AnalysisDetailPageData,
    AnalysisListItem,
    FullDishAnalysis,
)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

router = APIRouter(tags=["web"])


@router.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    """Home page with upload form."""

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={},
    )


@router.get("/history", response_class=HTMLResponse)
def history(
    request: Request,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """List past analyses."""

    rows = db.scalars(
        select(models.Analysis).order_by(models.Analysis.id.desc()).limit(200)
    ).all()
    items: list[AnalysisListItem] = []
    for r in rows:
        parsed = FullDishAnalysis.model_validate_json(r.result_json)
        items.append(
            AnalysisListItem(
                analysis_id=r.id,
                created_at=r.created_at.isoformat(),
                dish_name=r.dish_name,
                estimated_total_calories=parsed.estimated_total_calories,
                estimated_ready_meal_price_rub=parsed.estimated_ready_meal_price_rub,
            )
        )
    return templates.TemplateResponse(
        request=request,
        name="history.html",
        context={"items": items},
    )


@router.get("/analysis/{analysis_id}", response_class=HTMLResponse)
def analysis_detail(
    analysis_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """Single analysis view."""

    row = db.get(models.Analysis, analysis_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    data = FullDishAnalysis.model_validate_json(row.result_json)
    data.analysis_id = row.id
    page = AnalysisDetailPageData(analysis=data)
    return templates.TemplateResponse(
        request=request,
        name="analysis_detail.html",
        context={"page": page},
    )
