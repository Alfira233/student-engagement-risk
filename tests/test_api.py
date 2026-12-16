
"""Функциональные тесты REST API."""

from pathlib import Path
import json
import math
import pytest
from fastapi.testclient import TestClient
from api.main import app

# 1. Загружаем контрольные примеры.
PROJECT_DIR = Path(__file__).resolve().parents[1]

control_cases = json.loads(
    (PROJECT_DIR
        / "artifacts/infrastructure/api_control_cases.json"
    ).read_text(encoding="utf-8")
)
control_case = control_cases[0]

# 2. Создаём тестовый клиент.
@pytest.fixture(scope="module")
def client():

    # Контекстный менеджер обеспечивает выполнение
    # жизненного цикла приложения.
    with TestClient(app) as test_client:
        yield test_client

# 3. Проверяем доступность сервиса.
def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "OK"
    assert response.json()["model_loaded"] is True

# 4. Проверяем совпадение прогнозов API и модели.
@pytest.mark.parametrize("case", control_cases)
def test_predict(client, case):
    response = client.post("/predict", json=case["features"])

    assert response.status_code == 200
    result = response.json()
    assert result["model"] == "E5"
    assert 0 <= result["probability"] <= 1
    assert math.isclose(
        result["probability"],
        case["expected_probability"],
        rel_tol=0,
        abs_tol=1e-10
    )

    assert (result["prediction"] == case["expected_prediction"])
    assert result["prediction"] == int(result["probability"] >= result["threshold"])

# 5. Проверяем отсутствие обязательного признака.
def test_missing_feature(client):
    features = control_case["features"].copy()
    features.pop("clicks_current")
    response = client.post("/predict", json=features)
    assert response.status_code == 422

# 6. Проверяем наличие постороннего признака.
def test_extra_feature(client):
    features = control_case["features"].copy()
    features["target"] = 1
    response = client.post("/predict", json=features)
    assert response.status_code == 422

# 7. Проверяем некорректный тип данных.
def test_invalid_type(client):
    features = control_case["features"].copy()
    features["clicks_current"] = "incorrect"
    response = client.post("/predict", json=features)
    assert response.status_code == 422

# 8. Проверяем условие применимости модели.
@pytest.mark.parametrize("value", [0, -1])
def test_invalid_current_activity(client, value):
    features = control_case["features"].copy()
    features["clicks_current"] = value
    response = client.post("/predict", json=features)
    assert response.status_code == 422

# 9. Проверяем прогнозирование по идентификаторам.
def test_predict_student(client, monkeypatch):

    # Подменяем обращение к Redis контрольными данными.
    # Это позволяет проверить логику API независимо
    # от доступности внешнего хранилища.
    monkeypatch.setattr(
        app.state.online_store,
        "get_features",
        lambda *args: control_case["features"]
    )

    response = client.post(
        "/predict/student",
        json=control_case["entity"]
    )

    assert response.status_code == 200
    assert math.isclose(
        response.json()["probability"],
        control_case["expected_probability"],
        rel_tol=0,
        abs_tol=1e-10
    )

# 10. Проверяем обработку отсутствующего объекта.
def test_student_not_found(client, monkeypatch):
    def missing_student(*args):
        raise KeyError("Student not found")
    monkeypatch.setattr(
        app.state.online_store,
        "get_features",
        missing_student
    )
    response = client.post("/predict/student", json=control_case["entity"])
    assert response.status_code == 404

# 11. Проверяем некорректный идентификатор.
def test_invalid_student_id(client):
    entity = control_case["entity"].copy()
    entity["id_student"] = -1
    response = client.post("/predict/student", json=entity)
    assert response.status_code == 422
