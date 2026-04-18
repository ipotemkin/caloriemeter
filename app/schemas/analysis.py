"""Public API analysis contracts."""

from enum import Enum

from pydantic import BaseModel, Field


class WeightSource(str, Enum):
    """Where final weight came from."""

    USER = "user"
    AI = "ai"


class IngredientItem(BaseModel):
    """Ingredient in final analysis."""

    name: str = ""
    weight_g: float = 0.0
    kcal_per_100g: float = 0.0
    estimated_calories: float = 0.0
    home_cost_rub: float = 0.0
    notes: str = ""


class SearchSourceItem(BaseModel):
    """Search provenance entry."""

    kind: str = ""
    query: str = ""
    url: str = ""
    title: str = ""
    snippet: str = ""


class FullDishAnalysis(BaseModel):
    """Complete analysis returned to clients."""

    analysis_id: int | None = None
    user_comments: str = ""
    dish_name: str = ""
    dish_category: str = ""
    cuisine: str = ""
    confidence: float = 0.0
    estimated_total_weight_g: float = 0.0
    user_weight_override_g: float | None = None
    final_weight_g: float = 0.0
    weight_source: WeightSource = WeightSource.AI
    ingredients: list[IngredientItem] = Field(default_factory=list)
    calories_per_100g: float = 0.0
    estimated_total_calories: float = 0.0
    estimated_ready_meal_price_rub: float = 0.0
    estimated_home_cooking_cost_rub: float = 0.0
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    search_sources: list[SearchSourceItem] = Field(default_factory=list)


class RecalculateIngredientInput(BaseModel):
    """Ingredient snapshot for recalculation."""

    name: str = ""
    weight_g: float = 0.0
    kcal_per_100g: float = 0.0
    home_cost_rub: float = 0.0


class RecalculateRequest(BaseModel):
    """Recalculate without new vision."""

    dish_name: str = ""
    previous_final_weight_g: float = 0.0
    user_weight_grams: float = 0.0
    ingredients: list[RecalculateIngredientInput] = Field(default_factory=list)
    previous_ready_meal_price_rub: float = 0.0


class RecalculateResponse(BaseModel):
    """Recalculated nutrition and prices."""

    dish_name: str = ""
    final_weight_g: float = 0.0
    user_weight_override_g: float | None = None
    weight_source: WeightSource = WeightSource.USER
    ingredients: list[IngredientItem] = Field(default_factory=list)
    calories_per_100g: float = 0.0
    estimated_total_calories: float = 0.0
    estimated_ready_meal_price_rub: float = 0.0
    estimated_home_cooking_cost_rub: float = 0.0
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AnalysisListItem(BaseModel):
    """Row for history table."""

    analysis_id: int
    created_at: str
    dish_name: str
    estimated_total_calories: float
    estimated_ready_meal_price_rub: float


class AnalysisDetailPageData(BaseModel):
    """Template context for detail page."""

    analysis: FullDishAnalysis
