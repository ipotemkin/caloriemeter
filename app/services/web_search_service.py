"""DuckDuckGo-backed web search layer for nutrition and Moscow prices."""

import logging

from ddgs import DDGS

from app.schemas.analysis import SearchSourceItem

logger = logging.getLogger(__name__)


def _dedupe(items: list[SearchSourceItem]) -> list[SearchSourceItem]:
    seen: set[str] = set()
    out: list[SearchSourceItem] = []
    for it in items:
        key = it.url or f"{it.query}|{it.title}"
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def _run_query(
    kind: str,
    query: str,
    max_results: int = 4,
) -> list[SearchSourceItem]:
    hits: list[SearchSourceItem] = []
    try:
        with DDGS() as ddgs:
            rows = ddgs.text(query, max_results=max_results)
        for r in rows:
            url = str(r.get("href") or r.get("url") or "")
            title = str(r.get("title") or "")
            body = str(r.get("body") or "")
            if not url and not body:
                continue
            hits.append(
                SearchSourceItem(
                    kind=kind,
                    query=query,
                    url=url,
                    title=title,
                    snippet=body[:2000],
                )
            )
    except Exception as exc:
        logger.warning(
            "web_search query failed kind=%s q=%r err=%s",
            kind,
            query,
            exc,
        )
        return []
    return hits


def nutrition_queries_for_dish_and_ingredients(
    dish_name: str,
    ingredient_names: list[str],
) -> list[tuple[str, str]]:
    """Build (kind, query) pairs for kcal lookup."""

    pairs: list[tuple[str, str]] = []
    pairs.append(("nutrition", f"{dish_name} калорийность 100 г"))
    pairs.append(("nutrition", f"{dish_name} calories 100g"))
    for name in ingredient_names[:12]:
        pairs.append(("nutrition", f"{name} калорийность 100 г"))
        pairs.append(("nutrition", f"{name} kcal 100g"))
    return pairs


def ready_meal_queries(dish_name: str) -> list[tuple[str, str]]:
    """Queries for mid-segment ready meal prices in Moscow."""

    return [
        ("ready_meal", f"{dish_name} цена Москва средний сегмент"),
        ("ready_meal", f"{dish_name} цена Москва обычная кофейня"),
        ("ready_meal", f"{dish_name} takeaway Москва цена"),
        ("ready_meal", f"{dish_name} цена Москва сеть кофеен"),
        ("ready_meal", f"{dish_name} заказать Москва цена"),
        ("ready_meal", f"{dish_name} цена Москва не премиум"),
    ]


def ingredient_price_queries(names: list[str]) -> list[tuple[str, str]]:
    """Retail ingredient prices in Moscow, RUB."""

    pairs: list[tuple[str, str]] = []
    for name in names[:15]:
        low = name.lower()
        queries = [
            f"купить {name} Москва",
            f"{name} купить Москва цена",
            f"{name} цена Москва руб",
            f"{name} цена за кг Москва",
        ]
        if "молок" in low:
            queries.append(f"{name} цена литр Москва")
        if any(x in low for x in ("кофе", "эспрессо", "coffee")):
            queries.append(f"{name} цена Москва магазин")
        for q in queries:
            pairs.append(("ingredient_price", q))
    return pairs


def collect_sources(
    pairs: list[tuple[str, str]],
) -> list[SearchSourceItem]:
    """Run search for each query and merge."""

    logger.debug("web_search collect queries=%s", len(pairs))
    all_hits: list[SearchSourceItem] = []
    for kind, q in pairs:
        all_hits.extend(_run_query(kind, q))
    return _dedupe(all_hits)


def gather_all_search_sources(
    dish_name: str,
    ingredient_names: list[str],
) -> list[SearchSourceItem]:
    """Nutrition + ready meal + ingredient retail searches."""

    nq = nutrition_queries_for_dish_and_ingredients(dish_name, ingredient_names)
    rq = ready_meal_queries(dish_name)
    iq = ingredient_price_queries(ingredient_names)
    return collect_sources(nq + rq + iq)
