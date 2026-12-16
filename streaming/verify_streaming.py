
"""Проверка согласованности PostgreSQL и Redis."""

from pathlib import Path
import json
import math
import os
import sys
import pandas as pd
import redis
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert( 0, str(PROJECT_DIR / "src/feature_store"))

from online_store import (OnlineFeatureStore, make_key)
metadata = json.loads(
    (
        PROJECT_DIR
        / "artifacts/model_metadata.json"
    ).read_text(encoding="utf-8")
)
FEATURES = metadata["features"]

database_url = URL.create(
    "postgresql+psycopg2",
    username="student_user",
    password=os.environ["POSTGRES_PASSWORD"],
    host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
    port=int(os.getenv("POSTGRES_PORT", "5433")),
    database="student_engagement"
)

engine = create_engine(database_url)

try:
    # Получаем последние наблюдения.
    latest = pd.read_sql(
        text("""
            SELECT DISTINCT ON (
                code_module,
                code_presentation,
                id_student
            ) *
            FROM feature_store.student_features_history
            ORDER BY
                code_module,
                code_presentation,
                id_student,
                week DESC
        """),
        engine
    )

finally:
    engine.dispose()

# Подключаемся к Redis.
redis_client = redis.Redis(
    host=os.getenv("REDIS_HOST", "127.0.0.1"),
    port=int(os.getenv("REDIS_PORT", "6380")),
    db=0,
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=5
)

online_store = OnlineFeatureStore(
    redis_client,
    FEATURES
)

expected_keys = set()
mismatches = []

# Сравниваем признаки всех объектов.
for row in latest.to_dict("records"):
    key = make_key(
        row["code_module"],
        row["code_presentation"],
        row["id_student"]
    )

    expected_keys.add(key)
    try:
        stored = online_store.get_features(
            row["code_module"],
            row["code_presentation"],
            row["id_student"]
        )

    except KeyError:
        mismatches.append({"key": key, "reason": "missing_key"})
        continue

    differences = []

    for feature in FEATURES:
        expected = row[feature]
        actual = stored[feature]
        if feature == "code_module":
            equal = actual == expected
        else:
            equal = math.isclose(
                float(actual),
                float(expected),
                rel_tol=0,
                abs_tol=1e-10
            )

        if not equal:
            differences.append(feature)

    if differences:
        mismatches.append({"key": key, "differences": differences})

# Проверяем полноту множества ключей.
actual_keys = set(redis_client.scan_iter( match="fs:v1:*"))

missing_keys = expected_keys - actual_keys
extra_keys = actual_keys - expected_keys

success = (
    len(latest) == 100
    and not missing_keys
    and not extra_keys
    and not mismatches
)

# Формируем итоговый отчёт.

report = {
    "expected_entities": len(latest),
    "redis_keys": len(actual_keys),
    "matching_entities":
        len(latest) - len(mismatches),
    "mismatched_entities": len(mismatches),
    "missing_keys": len(missing_keys),
    "extra_keys": len(extra_keys),
    "mismatch_examples": mismatches[:10],
    "status": "OK" if success else "ERROR"
}

print(json.dumps(report, ensure_ascii=False, indent=2))
report_path = (PROJECT_DIR / "streaming/streaming_check.json")
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
assert success, "Проверка потоковой обработки не пройдена."

print("Согласованность признаков подтверждена.")
