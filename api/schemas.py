
"""Схемы входных и выходных данных REST API."""

from pathlib import Path
import json

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    create_model
)


# 1. Определяем расположение проекта.
PROJECT_DIR = Path(__file__).resolve().parents[1]

# 2. Загружаем метаданные итоговой модели.
metadata = json.loads((PROJECT_DIR / "artifacts/model_metadata.json").read_text(encoding="utf-8"))
FEATURES = metadata["features"]


# 3. Определяем базовые правила валидации.
class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


# 4. Формируем описание входных признаков.
feature_fields = {}
for feature in FEATURES:
    if feature == "code_module":
        # Категориальный признак.
        feature_fields[feature] = (str, Field( ...,  min_length=1))
    elif feature == "clicks_current":
        # Прогнозирование выполняется только для студентов с положительной текущей активностью.
        feature_fields[feature] = (float, Field(..., gt=0))
    elif feature == "week":
        # Номер учебной недели.
        feature_fields[feature] = (int, Field(...))
    else:
        # Остальные числовые признаки.
        # Отрицательные значения могут быть допустимы для признаков изменения активности.
        feature_fields[feature] = (float, Field(...))


# 5. Создаём модель входных признаков.
StudentFeatures = create_model("StudentFeatures", __base__=StrictSchema, **feature_fields)


# 6. Схема запроса по идентификаторам студента.
class StudentRequest(StrictSchema):
    code_module: str = Field(..., min_length=1)
    code_presentation: str = Field(...,  min_length=1)
    id_student: int = Field(...,  gt=0)


# 7. Схема результата прогнозирования.
class PredictionResponse(BaseModel):
    model: str
    probability: float = Field(..., ge=0, le=1)
    prediction: int = Field(..., ge=0, le=1)
    threshold: float = Field(..., ge=0, le=1)
