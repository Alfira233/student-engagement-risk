# Тестирование программного решения

## Инструменты
Pytest, pytest-cov, coverage.py.

## Структура
- tests/unit/ — модульные тесты;
- tests/test_api.py — функциональные тесты API;
- tests/integration/ — интеграционные тесты Redis;
- run_block6_streaming.ps1 — потоковые проверки в Docker.

## Подготовка среды
Для повторения тестов Python используется отдельное окружение
с зависимостями из requirements-testing.txt.

Версии библиотек в этом файле соответствуют проверенной
среде Google Colab.

Для интеграционных тестов Redis требуется доступный
исполняемый файл redis-server.

Воспроизводимый вариант — выполнение в Google Colab или совместимой Linux-среде.

## Запуск тестов
```bash
python -m pip install -r requirements-testing.txt
python -m pytest tests/unit -v
python -m pytest tests/test_api.py -v
python -m pytest tests/integration -v
```

## Результаты

| Вид проверки | Успешно |
|---|---:|
| Unit tests | 77/77 |
| REST API | 19/19 |
| Redis | 5/5 |
| Потоковые проверки | 11/11 |

Итого: 101 успешно выполненный тест pytest и 11 отдельно
учитываемых интеграционных проверок.

## Покрытие программного кода
Общее покрытие: 94.43%.
Исполняемых строк: 413.
Покрыто строк: 390.
Не покрыто строк: 23.

Объединены пять файлов coverage: один из Google Colab
и четыре из контейнеризированной среды Docker.

Оценивались Python-файлы api, src и streaming.

Для воспроизведения объединенного результата необходимо
повторить сбор данных в двух средах и выполнить coverage combine
с общей конфигурацией .coveragerc.

Точная последовательность команд содержится в ноутбуке блока 6.

Отдельный запуск pytest-cov без Docker не воспроизводит
полное объединенное покрытие.

## Артефакты

- reports/block6_test_summary.csv;
- reports/streaming_integration_summary.csv;
- reports/coverage/coverage_report.txt;
- reports/coverage/coverage.json;
- reports/coverage/coverage.xml;
- reports/coverage/htmlcov/index.html.

Требование покрытия программного кода более 60% выполнено.
