"""Typical Moscow mass-market retail hints when search/LLM miss RUB."""

from __future__ import annotations

# Drinks usually sold by cup in cafés (price not proportional to liquid g).
_DRINK_PORTION_KEYS = (
    "капучино",
    "латте",
    "раф",
    "американо",
    "эспрессо",
    "мокко",
    "флэт",
    "сок",
    "смузи",
    "милкшейк",
    "какао",
    "лимонад",
    "глинтвейн",
)


def is_liquid_portion_dish(dish_name: str) -> bool:
    """True if dish is a drink priced per cup, not per gram in venues."""

    d = dish_name.lower()
    if any(k in d for k in _DRINK_PORTION_KEYS):
        return True
    if "чай" in d and "чайник" not in d and "чайная" not in d:
        return True
    return False


# Cakes/pastry: sold by slice or piece; café price is not RUB per cake gram.
_BAKERY_SLICE_KEYS = (
    "торт",
    "рулет",
    "пирожное",
    "пирог",
    "кекс",
    "чизкейк",
    "десерт",
    "выпечк",
    "тарт",
    "брауни",
    "маффин",
    "эклер",
    "медовик",
    "наполеон",
    "суфле",
    "пахлава",
    "круассан",
)


def is_bakery_slice_portion_dish(dish_name: str) -> bool:
    """True if venue price is typically per serving, not per total grams."""

    d = dish_name.lower()
    return any(k in d for k in _BAKERY_SLICE_KEYS)


def _rub_per_gram(name: str) -> float:
    """Rough RUB per gram for home cooking (Moscow retail, typical)."""

    n = name.lower()
    if "молок" in n or "сливк" in n:
        return 0.12
    if "молочн" in n and "пен" in n:
        return 0.12
    if any(x in n for x in ("эспрессо", "кофе", "coffee", "латте", "капуч")):
        return 0.32
    if "сахар" in n:
        return 0.05
    if "вода" in n and "минерал" not in n:
        return 0.002
    if "масл" in n and "сливоч" in n:
        return 1.2
    if "хлеб" in n:
        return 0.35
    return 0.18


def ingredient_portion_cost_fallback(name: str, weight_g: float) -> float:
    """Fallback ingredient line cost from typical RUB/gram * portion grams."""

    rate = _rub_per_gram(name)
    raw = weight_g * rate
    return round(max(raw, 0.5), 2)


def ready_meal_fallback_rub(dish_name: str) -> float:
    """Typical one-portion price when model returns 0 (mid segment)."""

    d = dish_name.lower()
    if any(x in d for x in _DRINK_PORTION_KEYS):
        return 170.0
    if any(x in d for x in _BAKERY_SLICE_KEYS):
        return 190.0
    if "пицц" in d:
        return 520.0
    if "бургер" in d:
        return 390.0
    if "суши" in d or "ролл" in d:
        return 420.0
    return 260.0
