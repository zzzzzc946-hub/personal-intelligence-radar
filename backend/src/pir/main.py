from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from pir.api.routes.governance import router as governance_router
from pir.api.routes.health import router as health_router
from pir.api.routes.intelligence import router as intelligence_router
from pir.api.routes.knowledge import router as knowledge_router
from pir.api.routes.operations import router as operations_router
from pir.api.routes.platforms import router as platforms_router
from pir.api.routes.setup import router as setup_router
from pir.api.routes.trends import router as trends_router
from pir.core.settings import Settings, get_settings
from pir.db.session import build_engine


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if resolved_settings.database_url.startswith("sqlite:///"):
            database_path = Path(resolved_settings.database_url.removeprefix("sqlite:///"))
            database_path.parent.mkdir(parents=True, exist_ok=True)

        engine = build_engine(resolved_settings.database_url)
        app.state.engine = engine

        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="Personal Intelligence Radar API",
        version="0.1.1",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(intelligence_router, prefix="/api/v1")
    app.include_router(governance_router, prefix="/api/v1")
    app.include_router(knowledge_router, prefix="/api/v1")
    app.include_router(operations_router, prefix="/api/v1")
    app.include_router(platforms_router, prefix="/api/v1")
    app.include_router(setup_router, prefix="/api/v1")
    app.include_router(trends_router, prefix="/api/v1")
    web_directory = files("pir.web")
    index_path = Path(str(web_directory / "index.html"))
    if index_path.is_file():
        app.mount("/", StaticFiles(directory=str(web_directory), html=True), name="workbench")
    return app


app = create_app()
