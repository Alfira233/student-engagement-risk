"""Модульные тесты оперативного хранилища признаков."""
import json
from unittest.mock import Mock
import pytest
from src.feature_store.online_store import (OnlineFeatureStore,  make_key, UPSERT_SCRIPT)

# 1. Подготовка тестовых объектов
@pytest.fixture
def store(model_metadata):
    """Создание хранилища с mock-клиентом Redis."""
    client = Mock()
    instance = OnlineFeatureStore(client, model_metadata["features"])
    return instance

@pytest.fixture
def valid_row(control_case):
    """Формирование полной записи Feature Store."""
    return {**control_case["features"], **control_case["entity"]}

# 2. Тестирование формирования ключей
@pytest.mark.parametrize("student_id", [12345, "12345"])
def test_make_key(student_id):
    """Проверка формирования уникального ключа."""
    key = make_key("AAA", "2014J", student_id)
    assert key == "fs:v1:AAA:2014J:12345"

def test_invalid_key():
    """Проверка некорректного идентификатора."""
    with pytest.raises(ValueError): make_key("AAA", "2014J", "incorrect")

# 3. Тестирование инициализации
def test_initialization(store, model_metadata):
    """Проверка инициализации хранилища."""
    assert store.features == model_metadata["features"]
    store.client.register_script.assert_called_once_with(UPSERT_SCRIPT)

# 4. Тестирование записи признаков
@pytest.mark.parametrize("write_result", [0, 1])
def test_write_features(store, valid_row, write_result):
    """Проверка формирования сохраняемой записи."""
    store.upsert.return_value = write_result

    # Дополнительное поле не должно сохраняться.
    valid_row["target"] = 1
    result = store.write_features(valid_row)
    assert result == write_result
    call_args = store.upsert.call_args.kwargs
    expected_key = make_key(
        valid_row["code_module"],
        valid_row["code_presentation"],
        valid_row["id_student"]
    )

    assert call_args["keys"] == [expected_key]
    payload = json.loads(call_args["args"][0])
    assert payload["feature_version"] == "v1"
    assert payload["id_student"] == valid_row["id_student"]
    assert payload["code_presentation"] == (valid_row["code_presentation"])
    assert "target" not in payload
    for feature in store.features: assert payload[feature] == valid_row[feature]

def test_write_missing_feature(store, valid_row):
    """Проверка записи с отсутствующим признаком."""
    valid_row.pop("clicks_current")
    with pytest.raises(KeyError):store.write_features(valid_row)
    store.upsert.assert_not_called()


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_write_invalid_number(store, valid_row, value):
    """Проверка записи некорректных числовых значений."""
    valid_row["clicks_current"] = value
    with pytest.raises(ValueError): store.write_features(valid_row)
    store.upsert.assert_not_called()

# 5. Тестирование получения признаков
def test_get_features(store, valid_row):
    """Проверка получения утвержденных признаков."""
    payload = valid_row.copy()
    payload["feature_version"] = "v1"
    store.client.get.return_value = json.dumps(payload)
    result = store.get_features(
        valid_row["code_module"],
        valid_row["code_presentation"],
        valid_row["id_student"])
    assert set(result) == set(store.features)
    for feature in store.features: assert result[feature] == valid_row[feature]


def test_missing_entity(store):
    """Проверка отсутствующего объекта."""
    store.client.get.return_value = None
    with pytest.raises(KeyError): store.get_features("AAA", "2014J", 12345)

def test_invalid_json(store):
    """Проверка поврежденной JSON-записи."""
    store.client.get.return_value = "incorrect_json"
    with pytest.raises(json.JSONDecodeError): store.get_features("AAA", "2014J", 12345)

def test_incomplete_payload(store, valid_row):
    """Проверка неполного набора сохраненных признаков."""
    valid_row.pop("clicks_current")
    store.client.get.return_value = json.dumps(valid_row )

    with pytest.raises(KeyError):
        store.get_features(
            valid_row["code_module"],
            valid_row["code_presentation"],
            valid_row["id_student"]
        )
