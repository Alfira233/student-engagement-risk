
"""Загрузка исторических признаков в тестовый PostgreSQL."""

from pathlib import Path
import os

import pandas as pd

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


PROJECT_DIR = Path(__file__).resolve().parents[1]

# Получаем пароль из переменной окружения.
password = os.environ["POSTGRES_PASSWORD"]

# Формируем параметры подключения.
database_url = URL.create(
    "postgresql+psycopg2",
    username="student_user",
    password=password,
    host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
    port=int(os.getenv("POSTGRES_PORT", "5433")),
    database="student_engagement"
)

engine = create_engine(
    database_url,
    pool_pre_ping=True
)

# Загружаем демонстрационные данные.
sample_path = (
    PROJECT_DIR
    / "data/samples/streaming_features.csv"
)

df = pd.read_csv(sample_path)

# Проверяем составной ключ.
key_columns = [
    "code_module",
    "code_presentation",
    "id_student",
    "week"
]

assert not df.duplicated(
    subset=key_columns
).any()

# Используем ранее разработанную SQL-схему.

schema_path = (
    PROJECT_DIR
    / "sql/feature_store_schema.sql"
)
schema_sql = schema_path.read_text(
    encoding="utf-8"
)

# Техническое время загрузки формируется PostgreSQL.

df = df.drop(
    columns=["loaded_at"],
    errors="ignore"
)

try:

    with engine.begin() as connection:

        connection.execute(text(schema_sql))

        # Очищаем только демонстрационную таблицу
        # в отдельной контейнеризированной базе.

        connection.execute(text("""
            TRUNCATE TABLE
            feature_store.student_features_history
        """))

        df.to_sql(
            name="student_features_history",
            schema="feature_store",
            con=connection,
            if_exists="append",
            index=False,
            chunksize=500
        )

        loaded_rows = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM feature_store.student_features_history
            """)
        ).scalar_one()

        assert loaded_rows == len(df)

    print("Загружено наблюдений:", loaded_rows)
    print("Демонстрационная база подготовлена.")

finally:

    engine.dispose()
