from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import Engine, text

from pir.api.dependencies import get_engine

router = APIRouter(tags=["health"])
engine_dependency = Depends(get_engine)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    application: Literal["ok"]
    database: Literal["ok"]


@router.get("/health", operation_id="get_health", response_model=HealthResponse)
def get_health(engine: Engine = engine_dependency) -> HealthResponse:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()

    return HealthResponse(status="ok", application="ok", database="ok")
