
"""Получение событий Kafka и обновление Redis."""

from pathlib import Path
import json
import os
import sys
import redis
from kafka import KafkaConsumer
from kafka.structs import TopicPartition, OffsetAndMetadata


# 1. Определяем расположение проекта.
PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR / "src/feature_store"))
from online_store import OnlineFeatureStore, make_key


# 2. Загружаем метаданные итоговой модели.
metadata = json.loads((PROJECT_DIR / "artifacts/model_metadata.json").read_text(encoding="utf-8"))
FEATURES = metadata["features"]
TOPIC = "student.features.v1"
GROUP_ID = "feature-store-v1"

# 3. Определяем идентификатор экземпляра Consumer.
consumer_id = os.getenv("CONSUMER_ID", "consumer-1")

# 4. Подключаемся к Redis.
redis_client = redis.Redis(
    host=os.getenv("REDIS_HOST", "127.0.0.1"),
    port=int(os.getenv("REDIS_PORT", "6380")),
    db=0,
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=5
)


# Проверяем доступность оперативного хранилища.
redis_client.ping()
print("Подключение к Redis установлено.")

# Используем ранее разработанный Python API.
online_store = OnlineFeatureStore(redis_client, FEATURES)

# 5. Настраиваем Kafka Consumer.

consumer = KafkaConsumer(
    TOPIC,

    # Явно указываем IPv4-адрес брокера Kafka.
    bootstrap_servers=[os.getenv("KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092")],

    # Версия брокера соответствует Docker Compose.
    api_version=(3, 9, 0),

    # Увеличиваем время ожидания подключения.
    bootstrap_timeout_ms=30000,

    group_id=GROUP_ID,

    client_id=consumer_id,
    auto_offset_reset="earliest",

    # Отключаем автоматическую фиксацию Offset.
    enable_auto_commit=False,

    # Обрабатываем сообщения последовательно.
    max_poll_records=1,

    # Десериализуем ключ сообщения.
    key_deserializer=lambda key: key.decode("utf-8"),

    # Десериализуем JSON.
    value_deserializer=lambda value: json.loads(value.decode("utf-8"))
)


# 6. Инициализируем счётчики.
processed = 0
written = 0
skipped = 0
previous_assignment = None


print("=" * 60)
print("Kafka Consumer запущен:", consumer_id)
print("Группа потребителей:", GROUP_ID)
print("Kafka Topic:", TOPIC)
print("Ожидание событий...", flush=True)


try:
    # 7. Получаем сообщения Kafka.
    while True:
        records = consumer.poll(timeout_ms=1000, max_records=1)

        # Отображаем распределение партиций.
        assignment = sorted(item.partition for item in consumer.assignment())

        if assignment != previous_assignment:
            print("Назначенные партиции:", assignment, flush=True)
            previous_assignment = assignment


        # 8. Обрабатываем полученные сообщения.
        for partition, messages in records.items():
            for message in messages:
                event = message.value

                # Проверяем структуру события.
                if event["event_type"] != "student_features":
                    raise ValueError("Неизвестный тип события.")

                if event["schema_version"] != 1:
                    raise ValueError("Некорректная версия схемы.")

                if event["feature_version"] != "v1":
                    raise ValueError("Некорректная версия признаков.")

                if set(event["features"]) != set(FEATURES):
                    raise ValueError( "Некорректный состав признаков.")


                # Получаем идентификаторы объекта.
                entity = event["entity"]
                if (entity["code_module"] != event["features"]["code_module"]):
                    raise ValueError("Несогласованный код дисциплины.")


                # Формируем запись для Redis.
                row = {**event["features"], **entity}

                # Проверяем ключ маршрутизации.
                expected_key = make_key(
                    row["code_module"],
                    row["code_presentation"],
                    row["id_student"]
                )

                if message.key != expected_key:
                    raise ValueError("Некорректный ключ сообщения.")


                # 9. Атомарно обновляем Redis.
                # При ошибке записи выполнение прерывается, Offset не фиксируется.
                result = online_store.write_features(row)

                if result not in (0, 1):
                    raise RuntimeError("Неизвестный результат записи Redis.")

                # 10. Фиксируем смещение только после успешного завершения операции Redis.
                #
                # Kafka хранит смещение следующего сообщения, поэтому используем offset + 1.
                topic_partition = TopicPartition(message.topic, message.partition)
                consumer.commit(offsets={topic_partition: OffsetAndMetadata(message.offset + 1, "", -1)})

                # 11. Обновляем статистику.
                processed += 1
                if result == 1: written += 1
                else:
                    # Устаревшее наблюдение корректно отклонено механизмом Online Store.
                    skipped += 1

                # Периодически выводим результаты.
                if processed % 100 == 0:
                    print(
                        f"{consumer_id}: "
                        f"processed={processed}, "
                        f"written={written}, "
                        f"skipped={skipped}",
                        flush=True
                    )


except KeyboardInterrupt:
    print("Получена команда остановки.")

except Exception as error:
    print("Ошибка обработки:", error, flush=True)

    # При ошибке обработка прекращается.
    # Необработанное сообщение будет доступно повторно.
    raise
finally:
    # Закрываем Consumer без автоматического commit.
    consumer.close(autocommit=False)
    redis_client.close()

    # 12. Выводим итоговую статистику.
    print("=" * 60)
    print("Consumer:", consumer_id)
    print("Обработано:", processed)
    print("Записано:", written)
    print("Отклонено устаревших:", skipped)
