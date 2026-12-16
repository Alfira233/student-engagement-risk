
"""Асинхронная отправка исторических признаков в Kafka."""

from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import sys
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from kafka import KafkaProducer


# 1. Определяем расположение проекта.
PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR / "src/feature_store"))
from online_store import make_key


# 2. Загружаем метаданные итоговой модели.
metadata = json.loads((PROJECT_DIR / "artifacts/model_metadata.json").read_text(encoding="utf-8"))
FEATURES = metadata["features"]
TOPIC = "student.features.v1"

# 3. Подключаемся к PostgreSQL.
database_url = URL.create(
    "postgresql+psycopg2",
    username="student_user",
    password=os.environ["POSTGRES_PASSWORD"],
    host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
    port=int(os.getenv("POSTGRES_PORT", "5433")),
    database="student_engagement"
)
engine = create_engine(database_url)

# 4. Получаем исторические наблюдения.
# Сортировка обеспечивает последовательную отправку наблюдений по учебным неделям.
try:
    df = pd.read_sql(
        text("""
            SELECT *
            FROM feature_store.student_features_history
            ORDER BY
                week,
                code_module,
                code_presentation,
                id_student
        """),
        engine
    )
finally:
    engine.dispose()

assert len(df) > 0, "Отсутствуют данные для отправки."
print("Получено наблюдений из PostgreSQL:", len(df))

# 5. Настраиваем Kafka Producer.

# 5. Настраиваем Kafka Producer.
producer = KafkaProducer(
    # Явно указываем IPv4-адрес брокера Kafka.
    bootstrap_servers=[os.getenv("KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092")],
    # Версия брокера соответствует Docker Compose.
    api_version=(3, 9, 0),
    # Время ожидания подключения к брокеру.
    bootstrap_timeout_ms=30000,
    # Идентификатор Producer.
    client_id="student-feature-producer",
    # Ожидаем подтверждения записи брокером.
    acks="all",
    # Повторные попытки отправки.
    retries=10,
    retry_backoff_ms=500,
    # Сохраняем порядок сообщений при повторах.
    max_in_flight_requests_per_connection=1,
    # Небольшая задержка для группировки сообщений.
    linger_ms=10,
    # Сериализация ключа сообщения.
    key_serializer=lambda key: key.encode("utf-8"),
    # Сериализация содержимого сообщения.
    value_serializer=lambda value: json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False
    ).encode("utf-8")
)


# 6. Подготавливаем статистику отправки.
futures = []
delivery_stats = {"success": 0, "errors": 0}
partition_stats = {}

try:

    # 7. Формируем и асинхронно отправляем события.
    for row in df.to_dict("records"):
        # Формируем ключ объекта прогнозирования.
        entity_key = make_key(
            row["code_module"],
            row["code_presentation"],
            row["id_student"]
        )

        # Формируем идентификатор события.
        # Повторная отправка одного наблюдения сохраняет тот же идентификатор.
        event_id = hashlib.sha256(
            (
                entity_key
                + ":"
                + str(int(row["week"]))
            ).encode("utf-8")
        ).hexdigest()

        # Формируем структуру сообщения.
        event = {
            "event_id": event_id,
            "event_type": "student_features",
            "schema_version": 1,
            "feature_version": "v1",
            "event_time": datetime.now(timezone.utc).isoformat(),
            "entity": {
                "code_module": row["code_module"],
                "code_presentation": row["code_presentation"],
                "id_student": int(row["id_student"])
            },

            "features": {feature: row[feature] for feature in FEATURES}}

        # Асинхронная отправка.
        # Метод send возвращает объект Future.
        future = producer.send(
            TOPIC,
            key=entity_key,
            value=event
        )
        futures.append(future)

    # 8. Ожидаем завершения отправки.
    producer.flush(timeout=120)

    # 9. Проверяем подтверждения доставки.
    for future in futures:
        try:
            result = future.get(timeout=30)
            delivery_stats["success"] += 1
            partition = result.partition
            partition_stats[partition] = (partition_stats.get(partition, 0) + 1)
        except Exception as error:
            delivery_stats["errors"] += 1
            print("Ошибка доставки:", error)

finally:
    # Освобождаем ресурсы Producer.
    producer.close(timeout=30)

# 10. Выводим результаты отправки.
print("=" * 60)
print("РЕЗУЛЬТАТЫ РАБОТЫ KAFKA PRODUCER")
print("=" * 60)
print("Всего событий:", len(df))
print("Успешно доставлено:", delivery_stats["success"])
print("Ошибок доставки:", delivery_stats["errors"])
print("Распределение сообщений по партициям:")

for partition, count in sorted(partition_stats.items()):
    print(f"Партиция {partition}: {count}")

# 11. Проверяем полноту доставки.
assert delivery_stats["errors"] == 0
assert delivery_stats["success"] == len(df)
print("Отправка событий завершена успешно.")
