# Развертывание системы

## Требования

- Docker Desktop или Docker Engine;
- Docker Compose;
- Python 3.13 для выполнения Python-компонентов вне Docker;
- доступ к зависимостям и контейнерным образам.

## Конфигурация

В директории deployment находятся Dockerfile и файлы Compose.

Файл deployment/.env.example содержит шаблон параметров
окружения. Для обычного демонстрационного развертывания
необходимо создать собственный deployment/.env и задать
значение POSTGRES_PASSWORD.

Реальные пароли не должны добавляться в Git.

## Запуск REST API

Из корневой директории проекта в PowerShell:

```powershell
docker compose --env-file deployment/.env -f deployment/docker-compose.yml -f deployment/docker-compose.app.yml up -d --build api
```

Состояние сервиса:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Документация API:

http://127.0.0.1:8000/docs

## Изолированное потоковое тестирование
Для проверки PostgreSQL, Kafka и Redis используется
отдельная конфигурация deployment/docker-compose.block6.yml.

В PowerShell из корневой директории выполнить:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_block6_streaming.ps1
```

Сценарий создает отдельные контейнеры и тома,
загружает демонстрационные данные, проверяет обработку событий
и сохраняет отчеты и данные покрытия.

Не следует запускать load_sample.py на основной базе:
он очищает демонстрационную таблицу перед загрузкой.

Результаты локального тестирования сохраняются
в block6_streaming_evidence.zip.

После завершения тестовый сценарий удаляет только
собственную изолированную инфраструктуру.
