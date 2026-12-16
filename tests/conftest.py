"""Общие тестовые данные проекта."""

from pathlib import Path
import json
import pytest

# Определяем корневую директорию проекта.
PROJECT_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture
def control_case():
    """Возвращает контрольный пример прогнозирования."""

    path = (
        PROJECT_DIR
        / "artifacts/infrastructure/api_control_cases.json"
    )
    cases = json.loads(
        path.read_text(encoding="utf-8")
    )
    return cases[0]

@pytest.fixture
def valid_features(control_case):
    """Возвращает корректный набор входных признаков."""

    return control_case["features"].copy()

@pytest.fixture
def model_metadata():
    """Возвращает метаданные итоговой модели."""

    path = (
        PROJECT_DIR
        / "artifacts/model_metadata.json"
    )

    return json.loads(path.read_text(encoding="utf-8"))
