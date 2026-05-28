from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class UserDatasetResponse(BaseModel):
    """Датасет для владельца (мужчины)"""

    model_config = ConfigDict(from_attributes=True)

    questionnaire: Optional[Dict[str, Any]] = None
    version: int
    is_complete: bool
    created_at: datetime


class UserDatasetUpdate(BaseModel):
    """
    Обновление датасета.
    Все поля опциональны — обновляем только то, что пришло.
    """

    questionnaire: Optional[Dict[str, Any]] = None
    photo_preferences: Optional[List[Dict[str, Any]]] = None  # ← Добавлено
    dealbreakers: Optional[Dict[str, Any]] = None  # ← Добавлено


# Также добавь отсутствующие схемы для прогресса и версий:


class DatasetCompletionResponse(BaseModel):
    """Ответ для эндпоинта /dataset/progress"""

    percentage: int = 0
    is_completed: bool = False  # ← Здесь is_completed, т.к. это имя поля в схеме, а не в модели
    missing_sections: List[str] = []
    next_step: str = "completed"


class DatasetVersionResponse(BaseModel):
    """Ответ для эндпоинта /dataset/versions"""

    current_version: int
    versions: List[Dict[str, Any]] = []
