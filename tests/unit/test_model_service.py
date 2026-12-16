"""Модульные тесты сервиса прогнозирования."""
import json
from unittest.mock import Mock
import numpy as np
import pytest
from api import model_service
from api.model_service import ModelService

# 1. Подготовка изолированного сервиса
@pytest.fixture
def service(model_metadata):
    """Создание сервиса с mock-моделью."""

    # Создаем экземпляр без загрузки реальной модели.
    instance = ModelService.__new__(ModelService)

    instance.metadata = model_metadata
    instance.features = model_metadata["features"]
    instance.threshold = model_metadata["threshold"]

    # Имитируем работу обученной модели.
    instance.model = Mock()
    return instance

# 2. Тестирование прогнозирования
@pytest.mark.parametrize("probability", [0.0, 0.2, 0.5, 0.9, 1.0])
def test_prediction(service, valid_features, probability):
    """Проверка вероятности и бинарного прогноза."""
    service.model.predict_proba.return_value = (np.array([[1 - probability, probability]]))

    result = service.predict(valid_features)
    assert result["model"] == "E5"
    assert result["probability"] == probability
    assert result["prediction"] == int(probability >= service.threshold)
    assert result["threshold"] == service.threshold


def test_threshold_boundary(service, valid_features):
    """Проверка прогноза на границе рабочего порога."""
    probability = service.threshold
    service.model.predict_proba.return_value = (np.array([[1 - probability, probability]]))
    result = service.predict(valid_features)
    assert result["prediction"] == 1


def test_feature_order(service, valid_features):
    """Проверка порядка признаков при прогнозировании."""
    reversed_features = dict(reversed(list(valid_features.items())) )
    service.model.predict_proba.return_value = (np.array([[0.4, 0.6]]))

    service.predict(reversed_features)
    # Получаем DataFrame, переданный модели.
    model_input = (service.model.predict_proba.call_args.args[0])
    assert list(model_input.columns) == service.features

def test_missing_feature(service, valid_features):
    """Проверка отсутствующего признака."""
    valid_features.pop("clicks_current")
    with pytest.raises(ValueError): service.predict(valid_features)
    service.model.predict_proba.assert_not_called()

def test_extra_feature(service, valid_features):
    """Проверка постороннего признака."""
    valid_features["target"] = 1
    with pytest.raises(ValueError): service.predict(valid_features)
    service.model.predict_proba.assert_not_called()


@pytest.mark.parametrize(
    "probability",
    [float("nan"), float("inf"), float("-inf")]
)
def test_non_finite_probability(service, valid_features, probability):
    """Проверка некорректной вероятности."""
    service.model.predict_proba.return_value = (np.array([[0.0, probability]]))
    with pytest.raises(RuntimeError): service.predict(valid_features)

@pytest.mark.parametrize("probability", [-0.1, 1.1])
def test_probability_out_of_range(service, valid_features, probability):
    """Проверка вероятности вне диапазона [0, 1]."""
    service.model.predict_proba.return_value = (np.array([[0.0, probability]]))
    with pytest.raises(RuntimeError): service.predict(valid_features)

# 3. Тестирование инициализации сервиса
@pytest.fixture
def mocked_initialization(monkeypatch, tmp_path, model_metadata):
    """Подготовка изолированной загрузки модели."""
    metadata_path = tmp_path / "model_metadata.json"
    metadata_path.write_text(json.dumps(model_metadata), encoding="utf-8")
    fake_model = Mock()
    fake_model.feature_names_in_ = np.array(model_metadata["features"])
    fake_model.classes_ = np.array([0, 1])
    monkeypatch.setattr(model_service, "ARTIFACTS_DIR", tmp_path)
    monkeypatch.setattr(model_service.sklearn, "__version__", model_metadata["sklearn_version"])
    monkeypatch.setattr(model_service.joblib, "load", Mock(return_value=fake_model))
    monkeypatch.setattr(model_service, "check_is_fitted", Mock())
    return fake_model, metadata_path

def test_successful_initialization(mocked_initialization, model_metadata):
    """Проверка корректной инициализации сервиса."""
    instance = ModelService()
    assert instance.features == model_metadata["features"]
    assert instance.threshold == model_metadata["threshold"]

def test_incompatible_version(mocked_initialization, monkeypatch):
    """Проверка несовместимой версии Scikit-learn."""
    monkeypatch.setattr(model_service.sklearn, "__version__", "0.0.0"    )
    with pytest.raises(RuntimeError, match="Версия Scikit-learn"): ModelService()


def test_incompatible_feature_order( mocked_initialization):
    """Проверка несогласованного порядка признаков."""
    fake_model, _ = mocked_initialization
    fake_model.feature_names_in_ = (fake_model.feature_names_in_[::-1])
    with pytest.raises(RuntimeError, match="Несогласованный состав"):  ModelService()

def test_invalid_classes(mocked_initialization):
    """Проверка некорректного порядка классов."""
    fake_model, _ = mocked_initialization
    fake_model.classes_ = np.array([1, 0])
    with pytest.raises(RuntimeError, match="Некорректный порядок классов"): ModelService()


@pytest.mark.parametrize("threshold", [-0.1, 1.1])
def test_invalid_threshold(
    mocked_initialization,
    threshold
):
    """Проверка некорректного порога модели."""
    _, metadata_path = mocked_initialization
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["threshold"] = threshold
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(RuntimeError, match="Некорректный рабочий порог"): ModelService()
