# Caloriemeter

Веб-приложение для анализа фото блюда: распознавание, калорийность, ориентиры
цен «готовое в Москве» и «дома», с сохранением истории в SQLite.

## Архитектура и стек

**Стек**

- **Python 3**, **FastAPI** — HTTP API и точка входа (`app/main.py`).
- **Jinja2** — серверные шаблоны (`templates/`), **статика** — `static/`.
- **SQLAlchemy 2** + **SQLite** — модели (`app/db/models.py`), сессия
  (`app/db/session.py`), файл БД по умолчанию `data/app.db`.
- **OpenAI Python SDK** — вызовы совместимого API (по умолчанию
  [ProxyAPI](https://proxyapi.ru) к OpenAI-совместимому эндпоинту).
- **Pydantic / pydantic-settings** — схемы и конфигурация из `.env`.
- **httpx** — транзитивно для SDK.
- **ddgs** — веб-поиск (DuckDuckGo) для подсказок по калориям и ценам.
- **python-multipart** — загрузка изображений формой.

**Слои**

1. **Web** — `app/web/routes.py`: форма, история, карточка анализа.
2. **API** — `app/api/v1.py`: программный доступ (multipart).
3. **Сервисы** — оркестрация в `app/services/analysis_service.py`;
   отдельные модули: vision, normalization, nutrition, pricing, aggregation,
   web search, расчёты и эвристики цен в `analysis_compute.py`,
   `retail_fallbacks.py`.
4. **LLM-шлюз** — `app/services/llm_gateway.py`: JSON-ответы, vision с
   `image_url` (base64 data URL).
5. **Промпты** — константы **Prompt A–F** в `app/services/prompts.py`.

```mermaid
flowchart TB
  subgraph client [Клиент]
    B[Браузер / API клиент]
  end
  subgraph app [Приложение]
    W[Web routes]
    A[API v1]
    O[analysis_service]
  end
  subgraph llm [LLM]
    V[Vision модель]
    R[Reasoning модель]
  end
  subgraph ext [Внешние]
    P[ProxyAPI / OpenAI]
    DDG[ddgs поиск]
    DB[(SQLite)]
  end
  B --> W
  B --> A
  W --> O
  A --> O
  O --> V
  O --> R
  O --> DDG
  V --> P
  R --> P
  O --> DB
```

**Модели:** для мультимодального шага задаётся `OPENAI_MODEL_VISION`; для
всех текстовых JSON-шагов — `OPENAI_MODEL_REASONING` (см. `app/core/config.py`).

## Порядок работы и этапы

Ниже — цепочка одного запуска анализа (`run_analysis` в
`app/services/analysis_service.py`). Комментарии пользователя
(`user_comments`) подмешиваются в пользовательские части промптов через
`app/utils/comment_prompt.py`.

### 1. Vision (LLM) — Prompt A

- **Вход:** байты изображения, опционально `user_weight_grams` (модель всё равно
  оценивает массу по фото), блок комментария.
- **Промпт:** `VISION_SYSTEM` + `VISION_USER` в `prompts.py`.
- **Выход:** название, категория, ингредиенты, оценка веса, порции,
  уверенность, assumptions/warnings.
- **Реализация:** `vision_service.analyze_dish_image` →
  `complete_json_vision` (модель vision).

### 2. Нормализация (LLM) — Prompt B

- **Вход:** JSON результата vision.
- **Промпт:** `NORMALIZE_SYSTEM` + `NORMALIZE_USER`.
- **Выход:** нормализованное блюдо, согласованные веса строк ингредиентов.
- **Реализация:** `normalization_service.normalize_vision`.

### 3. Масштабирование веса (без LLM)

- Базовый вес: из нормализации или vision; финальный: **вес пользователя**
  или базовый.
- Ингредиенты пересчитываются пропорционально:
  `scale_normalized_to_weight` в `analysis_compute.py`.

### 4. Веб-поиск (без LLM)

- **Модуль:** `web_search_service.gather_all_search_sources`.
- Запросы: калорийность блюда и ингредиентов, цены готового блюда в Москве
  (средний сегмент), розничные цены ингредиентов — через **ddgs**
  (`DDGS().text(...)`).
- Результаты — список `SearchSourceItem` (вид, запрос, URL, сниппет); попадают
  в промпты C–E и в итоговый ответ как `search_sources`.

### 5. Калорийность (LLM) — Prompt C

- **Вход:** нормализованное блюдо (уже под финальный вес) + отфильтрованные
  источники с `kind == "nutrition"`.
- **Промпт:** `NUTRITION_SYSTEM` + `NUTRITION_USER`.
- **Реализация:** `nutrition_service.estimate_nutrition`.

### 6. Цена готового блюда (LLM) — Prompt D

- **Вход:** нормализованное блюдо + источники `ready_meal` + текстовая
  инструкция по массе порции (`_portion_pricing_instruction` в
  `pricing_service.py`: явная порция пользователя vs оценка «одна порция»).
- **Промпт:** `READY_PRICE_SYSTEM` + `READY_PRICE_USER`.
- **Реализация:** `pricing_service.estimate_ready_meal_price`.
- **После LLM:** при нуле/сбое — `ready_meal_fallback_rub`; затем
  `scale_ready_meal_price` (напитки без пересчёта по граммам, выпечка —
  эвристики в `analysis_compute.py`).

### 7. Себестоимость дома (LLM) — Prompt E

- **Вход:** результат шага C (nutrition) + источники `ingredient_price` +
  список имён ингредиентов для строгого соответствия строкам `ingredient_costs`.
- **Промпт:** `HOME_COST_SYSTEM` + `HOME_COST_USER`.
- **Реализация:** `pricing_service.estimate_home_cooking_cost`.

### 8. Слияние чисел и строк таблицы (без LLM)

- `build_ingredient_items` объединяет нормализацию, калории и строки себестоимости.
- Итоговые ккал и ккал/100 г — из сумм по строкам и `final_weight_g`.
- «Дома» в рублях: сумма базовых cost × `(1 + HOME_COOKING_OVERHEAD)`.

### 9. Финальная агрегация (LLM) — Prompt F

- **Вход:** JSON всех промежуточных стадий + `computed_summary` (уже
  посчитанные итоги: веса, ингредиенты с ценами/ккал, цены готовое/дома).
- **Промпт:** `FINAL_AGG_SYSTEM` + `FINAL_AGG_USER`.
- **Реализация:** `aggregation_service.aggregate_final`.
- **Важно:** при ошибке парсинга/LLM итоговые числа и таблица **восстанавливаются
  из `computed_summary`** в `analysis_service` (агрегатор в основном для
  assumptions, warnings и согласованности текстов).

### 10. Сохранение (без LLM)

- Запись `Analysis`, строки `SearchSource`, аудит стадий в `AuditTrail`,
  `commit`.

## Инструкция по запуску

1. **Клонировать / открыть** каталог проекта.

2. **Виртуальное окружение и зависимости** (пример без Makefile):

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

   В репозитории есть `Makefile` с целями `venv`, `install` и др. — можно
   использовать их, если у вас настроены локальные алиасы (`pipi` и т.д.).

3. **Переменные окружения:** скопируйте `.env.example` в `.env` и задайте
   минимум `PROXYAPI_API_KEY` (или ключ совместимого API). При необходимости
   переопределите `OPENAI_BASE_URL`, модели и `DATABASE_URL`.

4. **Запуск сервера:**

   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

5. Откройте в браузере `http://127.0.0.1:8000` (главная форма и история).

Каталог `data/` создаётся при старте приложения; в нём по умолчанию лежит
`app.db`.

## Зависимости

Файл `requirements.txt` (версии — нижние границы, совместимые с pip):

| Пакет | Назначение |
|-------|------------|
| `fastapi` | Веб-фреймворк, маршруты |
| `uvicorn[standard]` | ASGI-сервер |
| `jinja2` | Шаблоны HTML |
| `python-multipart` | Загрузка файлов |
| `pydantic` | Схемы данных |
| `pydantic-settings` | Настройки из `.env` |
| `sqlalchemy` | ORM и SQLite |
| `openai` | Клиент LLM API |
| `httpx` | HTTP-клиент (SDK) |
| `ddgs` | Поиск в интернете для контекста промптов |
| `python-dotenv` | Загрузка `.env` (часто через pydantic-settings) |

Точные строки см. в `requirements.txt`.

## Дополнительно: переменные окружения

| Переменная | Описание |
|------------|----------|
| `PROXYAPI_API_KEY` | Ключ API |
| `OPENAI_MODEL_VISION` | Модель для фото (Prompt A) |
| `OPENAI_MODEL_REASONING` | Модель для текста (B, C, D, E, F) |
| `OPENAI_BASE_URL` | Базовый URL API (по умолчанию ProxyAPI) |
| `DATABASE_URL` | DSN SQLAlchemy |
| `APP_ENV` | Окружение (например `dev`) |
| `HOME_COOKING_OVERHEAD` | Доля накладных к сумме «дома» (по умолчанию `0.10`) |

Полный список полей — `app/core/config.py`.
