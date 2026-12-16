"""Модульные тесты схем валидации REST API."""

import pytest
from pydantic import ValidationError

from api.schemas import (
    StudentFeatures,
    StudentRequest,
    PredictionResponse
)

# 1. Тестирование входных признаков
def test_valid_features(valid_features):
    """Проверка корректного набора признаков."""
    result = StudentFeatures.model_validate(valid_features)

    assert result.model_dump() == valid_features

def test_missing_feature(valid_features):
    """Проверка отсутствующего обязательного признака."""
    valid_features.pop("clicks_current")
    with pytest.raises(ValidationError): StudentFeatures.model_validate(valid_features)

def test_extra_feature(valid_features):
    """Проверка постороннего признака."""
    valid_features["target"] = 1
    with pytest.raises(ValidationError): StudentFeatures.model_validate(valid_features)

@pytest.mark.parametrize("value", [0, -1, -100])
def test_invalid_activity(valid_features, value):
    """Проверка недопустимой текущей активности."""
    valid_features["clicks_current"] = value
    with pytest.raises(ValidationError): StudentFeatures.model_validate(valid_features)

@pytest.mark.parametrize("value", ["incorrect", "10", None, True])
def test_invalid_feature_type(valid_features, value):
    """Проверка некорректного типа признака."""
    valid_features["clicks_current"] = value
    with pytest.raises(ValidationError):
        StudentFeatures.model_validate(valid_features)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_features(valid_features, value):
    """Проверка NaN и бесконечных значений."""
    valid_features["clicks_mean4"] = value
    with pytest.raises(ValidationError): StudentFeatures.model_validate(valid_features)


def test_empty_module(valid_features):
    """Проверка пустого кода дисциплины."""
    valid_features["code_module"] = ""
    with pytest.raises(ValidationError): StudentFeatures.model_validate(valid_features)


def test_invalid_week_type(valid_features):
    """Проверка некорректного типа учебной недели."""
    valid_features["week"] = 3.5
    with pytest.raises(ValidationError): StudentFeatures.model_validate(valid_features)


def test_negative_trend(valid_features):
    """Проверка допустимого отрицательного тренда."""
    valid_features["clicks_trend"] = -5.0
    result = StudentFeatures.model_validate(valid_features)

    assert result.clicks_trend == -5.0


# 2. Тестирование идентификаторов студента
def test_valid_student_request(control_case):
    """Проверка корректных идентификаторов."""
    result = StudentRequest.model_validate(control_case["entity"])
    assert result.id_student > 0


@pytest.mark.parametrize("value", [0, -1, -100])
def test_invalid_student_id(control_case, value):
    """Проверка недопустимого идентификатора."""
    entity = control_case["entity"].copy()
    entity["id_student"] = value
    with pytest.raises(ValidationError):
        StudentRequest.model_validate(entity)


def test_empty_presentation(control_case):
    """Проверка пустого кода учебной презентации."""
    entity = control_case["entity"].copy()
    entity["code_presentation"] = ""
    with pytest.raises(ValidationError): StudentRequest.model_validate(entity)

# 3. Тестирование результата прогнозирования
@pytest.mark.parametrize("probability", [0.0, 0.5, 1.0])
def test_valid_prediction_response(probability):
    """Проверка допустимых значений вероятности."""
    result = PredictionResponse(
        model="E5",
        probability=probability,
        prediction=int(probability >= 0.5),
        threshold=0.5
    )
    assert result.probability == probability

@pytest.mark.parametrize("probability",  [-0.1, 1.1])
def test_invalid_probability(probability):
    """Проверка вероятности вне допустимого диапазона."""
    with pytest.raises(ValidationError):
        PredictionResponse(
            model="E5",
            probability=probability,
            prediction=1,
            threshold=0.5
        )

@pytest.mark.parametrize("prediction", [-1, 2])
def test_invalid_prediction(prediction):
    """Проверка некорректного бинарного прогноза."""
    with pytest.raises(ValidationError):
        PredictionResponse(
            model="E5",
            probability=0.7,
            prediction=prediction,
            threshold=0.5
        )


@pytest.mark.parametrize("threshold", [-0.1, 1.1])
def test_invalid_threshold(threshold):
    """Проверка недопустимого рабочего порога."""
    with pytest.raises(ValidationError):
        PredictionResponse(
            model="E5",
            probability=0.7,
            prediction=1,
            threshold=threshold
        )
