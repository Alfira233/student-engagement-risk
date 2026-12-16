
"""ETL-процесс формирования Offline Feature Store."""

from pathlib import Path
import os
import time
from sqlalchemy import create_engine, text


def run_etl(
    database_url,
    sql_dir,
    cleaned_file="cleaned_layer.sql",
    mode="refresh",
    week_from=3,
    week_to=None
):

    # 1. Проверяем корректность режима работы.
    if mode not in ("full", "refresh"):
        raise ValueError("Допустимые режимы: full, refresh")

    sql_dir = Path(sql_dir)

    # 2. Определяем состав SQL-скриптов.
    if mode == "full":
        scripts = [
            cleaned_file,
            "cleaned_indexes.sql",
            "enriched_layer.sql",
            "enriched_indexes.sql",
            "feature_store_schema.sql",
            "feature_store_backfill.sql"
        ]
    else:
        scripts = [
            "feature_store_schema.sql",
            "feature_store_backfill.sql"
        ]

    # 3. Проверяем наличие SQL-компонентов.
    for filename in scripts:
        path = sql_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"SQL-файл не найден: {path}")
        if path.stat().st_size == 0:
            raise ValueError(f"SQL-файл пуст: {path}")

    # 4. Создаём подключение к PostgreSQL.
    engine = create_engine(
        database_url,
        pool_pre_ping=True
    )

    start = time.perf_counter()

    print("=" * 60, flush=True)
    print("ЗАПУСК ETL-ПРОЦЕССА", flush=True)
    print("Режим:", mode, flush=True)
    print("=" * 60, flush=True)

    try:

        # 5. Выполняем операции в одной транзакции.
        # При возникновении ошибки незавершённые изменения автоматически отменяются.
        with engine.begin() as connection:

            # Ограничиваем время ожидания блокировок.
            connection.execute(text("SET LOCAL lock_timeout = '15s'"))

            # Ограничиваем время отдельного SQL-запроса.
            timeout = ("15min"
                if mode == "full"
                else "5min"
            )

            connection.execute(text(f"SET LOCAL statement_timeout = '{timeout}'"))

            # 6. Проверяем входные данные для сокращённого режима.
            if mode == "refresh":
                source_exists = connection.execute(
                    text("""
                        SELECT to_regclass(
                            'enriched.student_weekly'
                        ) IS NOT NULL
                    """)
                ).scalar_one()

                if not source_exists:
                    raise RuntimeError("Таблица enriched.student_weekly "
                        "не найдена.")

                print("Enriched Layer доступен.", flush=True)

            # 7. Последовательно выполняем SQL-скрипты.
            for filename in scripts:
                stage_start = time.perf_counter()
                print("Начат этап:", filename, flush=True)
                script = (sql_dir / filename).read_text(encoding="utf-8")
                connection.execute(text(script))

                # Обновляем статистику PostgreSQL после создания индексов.
                if filename == "cleaned_indexes.sql":
                    connection.execute(text("ANALYZE cleaned.student_vle"))

                if filename == "enriched_indexes.sql":
                    connection.execute(text("ANALYZE enriched.student_weekly"))

                elapsed = (time.perf_counter() - stage_start)

                print(
                    f"Выполнен: {filename}; "
                    f"время: {elapsed:.2f} сек.",
                    flush=True)

            # 8. Определяем диапазон недель.
            max_week = connection.execute(
                text("""
                    SELECT MAX(week)
                    FROM enriched.student_weekly
                """)
            ).scalar_one()

            if max_week is None:
                raise RuntimeError("Enriched Layer не содержит данных.")

            max_week = int(max_week)

            if week_to is None: week_to = max_week
            if not 3 <= week_from <= week_to <= max_week:
                raise ValueError("Некорректный диапазон недель.")

            print(f"Диапазон недель: {week_from}–{week_to}", flush=True)

            # 9. Выполняем историческое заполнение.
            print("Начат расчёт исторических признаков.", flush=True)

            backfill_start = time.perf_counter()

            rows = connection.execute(
                text("""
                    SELECT feature_store.backfill_features(
                        :week_from,
                        :week_to
                    )
                """),
                {
                    "week_from": week_from,
                    "week_to": week_to
                }
            ).scalar_one()

            print(
                "Обработано записей:", rows,
                flush=True
            )

            print("Время Backfill, сек.:",
                round(time.perf_counter() - backfill_start, 2), flush=True)
            if rows <= 0:
                raise RuntimeError("Не обработано ни одной записи.")

            # 10. Проверяем итоговое количество записей.
            total_rows = connection.execute(
                text("""
                    SELECT COUNT(*)
                    FROM feature_store.student_features_history
                """)
            ).scalar_one()

            print(
                "Всего записей в Offline Feature Store:",
                total_rows,
                flush=True
            )

        # Выход из блока engine.begin()
        # подтверждает успешную транзакцию.
        print("=" * 60, flush=True)
        print("ETL-процесс успешно завершён.", flush=True)
        print("Общее время ETL, сек.:", round(time.perf_counter() - start, 2), flush=True)
        return int(rows)

    except Exception as error:
        print("Ошибка ETL-процесса:", error, flush=True)
        print("Незавершённая транзакция отменена.", flush=True)
        raise
    finally:
        engine.dispose()

if __name__ == "__main__":
    project_dir = Path(
        __file__
    ).resolve().parents[2]

    run_etl(
        database_url=os.environ["DATABASE_URL"],
        sql_dir=project_dir / "sql",
        cleaned_file=os.getenv(
            "CLEANED_SQL_FILE",
            "cleaned_layer.sql"
        ),
        mode=os.getenv(
            "ETL_MODE",
            "refresh"
        )
    )
