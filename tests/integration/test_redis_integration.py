"""Интеграционные тесты Redis, Feature Store и REST API."""

import shutil
import socket
import subprocess
import time
import uuid
import pytest
import redis
from fastapi.testclient import TestClient
from api.main import app
from src.feature_store.online_store import OnlineFeatureStore


# 1. Подготовка изолированного экземпляра Redis
@pytest.fixture(scope="module")
def redis_instance(tmp_path_factory):
    """Запускает отдельный тестовый сервер Redis."""
    executable = shutil.which("redis-server")

    assert executable is not None, ("Redis Server не установлен")

    # Определяем свободный локальный порт.
    with socket.socket() as server_socket:

        server_socket.bind(("127.0.0.1", 0))
        port = server_socket.getsockname()[1]

    # Создаем временную директорию Redis.
    redis_dir = tmp_path_factory.mktemp("redis")

    log_path = redis_dir / "redis.log"

    # Запускаем Redis без постоянного хранения данных.
    with log_path.open("w", encoding="utf-8") as log:

        process = subprocess.Popen(
            [
                executable,
                "--bind", "127.0.0.1",
                "--port", str(port),
                "--protected-mode", "yes",
                "--save", "",
                "--appendonly", "no",
                "--dir", str(redis_dir)
            ],
            stdout=log,
            stderr=subprocess.STDOUT
        )

        client = redis.Redis(
            host="127.0.0.1",
            port=port,
            db=0,
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=2
        )
        try:
            # Ожидаем готовности Redis.
            for _ in range(50):
                if process.poll() is not None:
                    pytest.fail("Redis завершился при запуске")
                try:
                    if client.ping():
                        break
                except redis.exceptions.RedisError:
                    time.sleep(0.2)
            else:
                pytest.fail("Redis не готов к подключению")
            yield client, port
        finally:

            # Освобождаем ресурсы после тестирования.
            client.close()

            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


# 2. Формирование тестовых объектов
@pytest.fixture
def real_store(redis_instance, model_metadata):
    """Возвращает реальный Online Feature Store."""
    redis_client, _ = redis_instance

    return OnlineFeatureStore(redis_client, model_metadata["features"])

@pytest.fixture
def test_row(control_case):
    """Формирует изолированную тестовую запись."""
    row = {**control_case["features"], **control_case["entity"]}

    # Используем отдельный тестовый идентификатор.
    row["id_student"] = uuid.uuid4().int % 1000000000 + 1

    return row

@pytest.fixture
def api_client(redis_instance, monkeypatch):
    """Подключает REST API к тестовому Redis."""
    _, port = redis_instance

    # Передаем параметры подключения.
    monkeypatch.setenv("REDIS_HOST", "127.0.0.1")
    monkeypatch.setenv("REDIS_PORT", str(port))

    # Запускаем приложение с реальной моделью.
    with TestClient(app) as client: yield client

def get_entity(row):
    """Формирует идентификаторы объекта."""
    return {
        "code_module": row["code_module"],
        "code_presentation": row["code_presentation"],
        "id_student": row["id_student"]
    }

# 3. Проверка записи и получения признаков

def test_redis_write_read(real_store, test_row):
    """Проверка записи и чтения признаков."""
    result = real_store.write_features(test_row)
    assert result == 1
    received = real_store.get_features(**get_entity(test_row))

    expected = {
        feature: test_row[feature]
        for feature in real_store.features
    }

    assert received == expected

# 4. Проверка защиты от устаревших данных
def test_reject_outdated_features(real_store, test_row):
    """Устаревшие признаки не заменяют актуальные."""

    current_row = test_row.copy()
    current_row["week"] = 10

    # Записываем актуальные признаки.
    assert real_store.write_features(current_row) == 1

    # Формируем более раннее наблюдение.
    outdated_row = current_row.copy()
    outdated_row["week"] = 9
    outdated_row["clicks_current"] = 1.0

    # Lua-скрипт должен отклонить обновление.
    assert real_store.write_features(outdated_row) == 0

    # Проверяем сохранность актуальных признаков.
    received = real_store.get_features(
        **get_entity(current_row)
    )

    assert received["week"] == 10
    assert received["clicks_current"] == (current_row["clicks_current"])


# 5. Проверка взаимодействия REST API и Redis
def test_api_prediction_from_redis(
    real_store,
    test_row,
    api_client,
    control_case
):
    """Проверка прогноза по реальным данным Redis."""
    # Записываем признаки в оперативное хранилище.
    assert real_store.write_features(test_row) == 1

    # Отправляем запрос по идентификаторам студента.
    response = api_client.post("/predict/student", json=get_entity(test_row))
    assert response.status_code == 200
    result = response.json()

    # Проверяем идентификатор модели.
    assert result["model"] == "E5"

    # Сравниваем вероятность с контрольным прогнозом.
    assert result["probability"] == pytest.approx(
        control_case["expected_probability"],
        rel=0,
        abs=1e-10
    )
    assert result["prediction"] == (control_case["expected_prediction"])

# 6. Проверка отсутствующего объекта
def test_api_missing_redis_entity(api_client, test_row):
    """Проверка отсутствующего объекта в Redis."""
    response = api_client.post("/predict/student", json=get_entity(test_row))
    assert response.status_code == 404

# 7. Проверка некорректных признаков
def test_api_invalid_redis_features(
    real_store,
    test_row,
    api_client
):
    """API выявляет некорректные признаки из Redis."""

    invalid_row = test_row.copy()
    invalid_row["clicks_current"] = 0.0

    # Сохраняем запись для проверки валидации API.
    assert real_store.write_features(invalid_row) == 1

    response = api_client.post(
        "/predict/student",
        json=get_entity(invalid_row)
    )

    # Некорректные данные хранилища должны быть выявлены.
    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Некорректные признаки в Feature Store."
    )
