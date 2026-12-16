"""Модульные тесты ETL-процесса."""
from unittest.mock import MagicMock, Mock
import pytest
from src.feature_store import etl_pipeline
from src.feature_store.etl_pipeline import run_etl

# Тестовый URL подключения.
# Реальное подключение к PostgreSQL не выполняется.
DATABASE_URL = "postgresql://test:test@localhost/test"

# 1. Подготовка временных SQL-файлов
@pytest.fixture
def sql_dir(tmp_path):
    """Создание тестового набора SQL-скриптов."""
    filenames = [
        "cleaned_layer.sql",
        "cleaned_indexes.sql",
        "enriched_layer.sql",
        "enriched_indexes.sql",
        "feature_store_schema.sql",
        "feature_store_backfill.sql"
    ]

    for filename in filenames:
        (tmp_path / filename).write_text("SELECT 1;", encoding="utf-8")

    return tmp_path

# 2. Подготовка mock-подключения
@pytest.fixture
def mocked_database(monkeypatch):
    """Создание изолированного подключения."""
    engine = MagicMock()
    connection = MagicMock()
    engine.begin.return_value.__enter__.return_value = (connection)

    # Подменяем создание реального подключения.
    monkeypatch.setattr(
        etl_pipeline,
        "create_engine",
        Mock(return_value=engine))

    # Ответы тестовой базы данных.
    responses = {
        "source_exists": True,
        "max_week": 10,
        "backfill_rows": 100,
        "total_rows": 100}

    def execute(statement, *args, **kwargs):
        query = str(statement)
        result = Mock()
        if "to_regclass" in query:
            result.scalar_one.return_value = (responses["source_exists"])
        elif "MAX(week)" in query:
            result.scalar_one.return_value = (responses["max_week"])
        elif "backfill_features(" in query: result.scalar_one.return_value = (responses["backfill_rows"])
        elif "COUNT(*)" in query: result.scalar_one.return_value = (responses["total_rows"])
        return result

    connection.execute.side_effect = execute
    return engine, connection, responses

# 3. Проверка входных параметров
def test_invalid_mode(sql_dir):
    """Проверка недопустимого режима ETL."""
    with pytest.raises(ValueError, match="Допустимые режимы"):
        run_etl(DATABASE_URL, sql_dir, mode="incorrect")


def test_missing_sql_file(sql_dir):
    """Проверка отсутствующего SQL-файла."""
    (sql_dir / "feature_store_schema.sql").unlink()
    with pytest.raises(FileNotFoundError):
        run_etl(DATABASE_URL, sql_dir, mode="refresh")

def test_empty_sql_file(sql_dir):
    """Проверка пустого SQL-файла."""
    (sql_dir / "feature_store_schema.sql").write_text("")
    with pytest.raises(ValueError, match="SQL-файл пуст"):
        run_etl(DATABASE_URL, sql_dir, mode="refresh")

# 4. Проверка штатных сценариев ETL
@pytest.mark.parametrize("mode", ["full", "refresh"])
def test_successful_etl(sql_dir, mocked_database, mode):
    """Проверка успешного выполнения ETL."""
    engine, connection, _ = mocked_database
    result = run_etl(DATABASE_URL, sql_dir, mode=mode)
    assert result == 100

    # Проверяем освобождение ресурсов.
    engine.dispose.assert_called_once()

    # Проверяем выполнение SQL-операций.
    assert connection.execute.call_count > 0


def test_explicit_week_range(sql_dir, mocked_database):
    """Проверка заданного диапазона учебных недель."""
    _, connection, _ = mocked_database
    result = run_etl(
        DATABASE_URL,
        sql_dir,
        mode="refresh",
        week_from=4,
        week_to=8
    )
    assert result == 100

    # Проверяем параметры исторического заполнения.
    backfill_calls = [call
        for call in connection.execute.call_args_list
        if "backfill_features(" in str(call.args[0])
    ]

    assert len(backfill_calls) == 1
    assert backfill_calls[0].args[1] == {"week_from": 4, "week_to": 8}

# 5. Проверка исключительных ситуаций
def test_missing_enriched_layer(
    sql_dir,
    mocked_database
):
    """Проверка отсутствующего Enriched Layer."""
    engine, _, responses = mocked_database
    responses["source_exists"] = False
    with pytest.raises(RuntimeError, match="не найдена"):
        run_etl(DATABASE_URL, sql_dir, mode="refresh")
    engine.dispose.assert_called_once()

def test_empty_enriched_layer(sql_dir, mocked_database):
    """Проверка отсутствия исходных наблюдений."""
    engine, _, responses = mocked_database
    responses["max_week"] = None
    with pytest.raises(RuntimeError, match="не содержит данных"):
        run_etl(DATABASE_URL,  sql_dir, mode="refresh")
    engine.dispose.assert_called_once()

@pytest.mark.parametrize("week_from, week_to", [(2, 8), (8, 4), (3, 11)])
def test_invalid_week_range(sql_dir, mocked_database, week_from, week_to):
    """Проверка некорректного диапазона недель."""
    engine, _, _ = mocked_database
    with pytest.raises(ValueError, match="Некорректный диапазон"):
        run_etl(DATABASE_URL, sql_dir, week_from=week_from, week_to=week_to)
    engine.dispose.assert_called_once()

def test_empty_backfill(sql_dir, mocked_database):
    """Проверка отсутствия обработанных записей."""
    engine, _, responses = mocked_database
    responses["backfill_rows"] = 0
    with pytest.raises(RuntimeError, match="Не обработано ни одной записи"):
        run_etl(DATABASE_URL, sql_dir,  mode="refresh")

    engine.dispose.assert_called_once()


def test_database_error(sql_dir, mocked_database):
    """Проверка обработки ошибки базы данных."""
    engine, connection, _ = mocked_database
    connection.execute.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"):
        run_etl(DATABASE_URL, sql_dir, mode="refresh")

    # Проверяем освобождение ресурсов при ошибке.
    engine.dispose.assert_called_once()
