from collections.abc import Iterator
from typing import cast

from fastapi import Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from pir.db.session import build_session_factory


def get_engine(request: Request) -> Engine:
    return cast(Engine, request.app.state.engine)


def get_session(request: Request) -> Iterator[Session]:
    factory = build_session_factory(get_engine(request))
    with factory() as session:
        yield session
