
"""Загрузка итоговой модели и получение прогнозов."""

from pathlib import Path
import json
import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.utils.validation import check_is_fitted

# 1. Определяем расположение артефактов.
PROJECT_DIR = Path(__file__).resolve().parents[1]
ARTIFACTS_DIR = PROJECT_DIR / "artifacts"


class ModelService:
    def __init__(self):
        # 2. Загружаем метаданные модели.
        self.metadata = json.loads((ARTIFACTS_DIR / "model_metadata.json").read_text(encoding="utf-8"))

        self.features = self.metadata["features"]
        self.threshold = self.metadata["threshold"]

        # 3. Проверяем версию Scikit-learn.
        if sklearn.__version__ != self.metadata["sklearn_version"]:
            raise RuntimeError("Версия Scikit-learn не соответствует версии обучения модели.")

        # 4. Загружаем ранее обученный Pipeline.
        self.model = joblib.load(ARTIFACTS_DIR / "final_model.joblib")

        # 5. Проверяем готовность модели.
        check_is_fitted(self.model)

        # Проверяем порядок входных признаков.
        if list(self.model.feature_names_in_) != self.features:
            raise RuntimeError("Несогласованный состав входных признаков.")

        # Проверяем порядок классов.
        if self.model.classes_.tolist() != [0, 1]:
            raise RuntimeError("Некорректный порядок классов модели.")
        if not 0 <= self.threshold <= 1:
            raise RuntimeError("Некорректный рабочий порог.")

    def predict(self, features):
        """
        Получает входные признаки одного наблюдения
        и возвращает вероятность риска и бинарный прогноз.
        """
        # 6. Проверяем состав входных признаков.
        if set(features) != set(self.features):
            raise ValueError("Некорректный состав входных признаков.")

        # 7. Формируем DataFrame.
        # Порядок столбцов соответствует порядку обучения.
        X = pd.DataFrame(
            [features],
            columns=self.features
        )

        # 8. Получаем вероятность положительного класса.
        probability = float(self.model.predict_proba(X)[0, 1])

        # Проверяем корректность результата.
        if not np.isfinite(probability):
            raise RuntimeError("Получена некорректная вероятность.")
        if not 0 <= probability <= 1:
            raise RuntimeError("Вероятность находится вне диапазона [0, 1].")

        # 9. Формируем бинарный прогноз.
        prediction = int(probability >= self.threshold)

        # 10. Возвращаем результат.
        return {
            "model": self.metadata["model"],
            "probability": probability,
            "prediction": prediction,
            "threshold": self.threshold
        }
