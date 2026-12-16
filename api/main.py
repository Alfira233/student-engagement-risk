
"""REST API прогнозирования риска снижения активности."""

from contextlib import asynccontextmanager
from pathlib import Path
import os
import sys
import redis
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError
from api.schemas import (StudentFeatures, StudentRequest, PredictionResponse)

from api.model_service import ModelService

# 1. Подключаем ранее разработанный Online Feature Store.
PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR / "src/feature_store"))
from online_store import OnlineFeatureStore

# 2. Определяем жизненный цикл приложения.
@asynccontextmanager
async def lifespan(app):

    # Загружаем модель один раз при запуске сервиса.
    app.state.model_service = ModelService()

    # Создаём подключение к Redis.
    # Параметры подключения передаются через
    # переменные окружения.
    redis_client = redis.Redis(
        host=os.getenv(
            "REDIS_HOST",
            "127.0.0.1"
        ),
        port=int(
            os.getenv("REDIS_PORT", "6380")
        ),
        db=0,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5
    )

    # Используем Python API из блока 4.
    app.state.online_store = OnlineFeatureStore(redis_client,
        app.state.model_service.features)
    try:
        yield

    finally:
        # Освобождаем ресурсы при остановке приложения.
        redis_client.close()

# 3. Создаём приложение FastAPI.
app = FastAPI(
    title="Student Engagement Risk API",
    description=("Сервис прогнозирования риска снижения учебной активности студентов"),
    version="1.0.0",
    lifespan=lifespan
)

# 4. Проверка работоспособности сервиса.
@app.get("/health")
def health():

    return {
        "status": "OK",
        "model": app.state.model_service.metadata["model"],
        "model_loaded": True
    }

# 5. Прогнозирование по входным признакам.
@app.post("/predict", response_model=PredictionResponse)
def predict(data: StudentFeatures):

    # Валидация входных данных выполняется Pydantic.
    features = data.model_dump()

    # Получаем прогноз.
    result = app.state.model_service.predict(
        features
    )

    return result

# 6. Прогнозирование по идентификаторам студента.
@app.post("/predict/student", response_model=PredictionResponse)

def predict_student(data: StudentRequest):
    try:
        # Получаем последние признаки из Redis.
        features = app.state.online_store.get_features(
            data.code_module,
            data.code_presentation,
            data.id_student
        )

    except KeyError:
        # Запрошенный объект отсутствует в Online Store.
        raise HTTPException(status_code=404, detail="Признаки студента не найдены.")

    except redis.exceptions.RedisError:
        # Оперативное хранилище недоступно.
        raise HTTPException(status_code=503, detail="Online Feature Store недоступен.")

    # 7. Проверяем корректность полученных признаков.
    try:
        validated_features = StudentFeatures.model_validate(features)

    except ValidationError:
        raise HTTPException(status_code=500, detail="Некорректные признаки в Feature Store.")

    # 8. Получаем прогноз по проверенным признакам.
    result = app.state.model_service.predict(validated_features.model_dump())

    return result
