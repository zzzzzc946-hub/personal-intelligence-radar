import uuid
from typing import TypeVar

from sqlalchemy.orm import Session

from pir.db.base import Base

IntelligenceModel = TypeVar("IntelligenceModel", bound=Base)


class IntelligenceRepository:
    def add(self, session: Session, model: IntelligenceModel) -> IntelligenceModel:
        session.add(model)
        session.flush()
        return model

    def get(
        self,
        session: Session,
        model_type: type[IntelligenceModel],
        model_id: uuid.UUID,
    ) -> IntelligenceModel | None:
        return session.get(model_type, model_id)
