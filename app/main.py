"""FastAPI entrypoint: static files, templates, API, and web routes."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.v1 import router as api_router
from app.core.logging_config import configure_logging
from app.db.session import init_db
from app.web.routes import router as web_router

BASE_DIR = Path(__file__).resolve().parent.parent


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Ensure data dir and SQLite schema exist."""

    configure_logging()
    data_dir = BASE_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    yield


app = FastAPI(title="Caloriemeter", lifespan=lifespan)
app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static",
)
app.include_router(web_router)
app.include_router(api_router)
