"""Structured outputs for intermediate AI steps."""

from pydantic import BaseModel, Field


class IngredientVisionItem(BaseModel):
    """Single ingredient from vision."""

    name: str = ""
    estimated_weight_g: float = 0.0
    visible: bool = True
    notes: str = ""


class DishVisionResult(BaseModel):
    """Vision model dish recognition."""

    dish_name: str = ""
    dish_category: str = ""
    cuisine: str = ""
    ingredients: list[IngredientVisionItem] = Field(default_factory=list)
    estimated_total_weight_g: float = 0.0
    portion_count: float = 1.0
    confidence: float = 0.0
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class NormalizedIngredientItem(BaseModel):
    """Ingredient after normalization."""

    name: str = ""
    weight_g: float = 0.0
    kcal_per_100g_hint: float | None = None
    notes: str = ""


class NormalizedDishResult(BaseModel):
    """Normalized dish and ingredients."""

    dish_name: str = ""
    dish_category: str = ""
    cuisine: str = ""
    ingredients: list[NormalizedIngredientItem] = Field(default_factory=list)
    estimated_total_weight_g: float = 0.0
    portion_count: float = 1.0
    confidence: float = 0.0
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class NutritionIngredientLLM(BaseModel):
    """Per-ingredient nutrition from LLM."""

    name: str = ""
    weight_g: float = 0.0
    kcal_per_100g: float = 0.0
    estimated_calories: float = 0.0
    reliability_note: str = ""


class NutritionLLMResult(BaseModel):
    """Nutrition aggregation from LLM."""

    ingredients: list[NutritionIngredientLLM] = Field(default_factory=list)
    estimated_total_calories: float = 0.0
    calories_per_100g: float = 0.0
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ReadyMealPriceLLMResult(BaseModel):
    """Ready meal price estimate."""

    estimated_ready_meal_price_rub: float = 0.0
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class HomeIngredientCostLLM(BaseModel):
    """Home cooking line item."""

    name: str = ""
    weight_g: float = 0.0
    cost_rub: float = 0.0


class HomeCookingPriceLLMResult(BaseModel):
    """Home cooking cost estimate."""

    ingredient_costs: list[HomeIngredientCostLLM] = Field(default_factory=list)
    overhead_fraction: float = 0.10
    estimated_home_cooking_cost_rub: float = 0.0
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
