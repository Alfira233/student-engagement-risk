# REST API

## Программные компоненты

- api/main.py — маршруты FastAPI;
- api/schemas.py — схемы валидации;
- api/model_service.py — сервис прогнозирования.

## Endpoints

| Метод | Маршрут | Назначение |
|---|---|---|
| GET | /health | Проверка состояния сервиса |
| POST | /predict | Прогноз по 14 входным признакам |
| POST | /predict/student | Прогноз по составному ключу |
| GET | /docs | Документация OpenAPI |

## Результат прогнозирования

Ответ содержит:

- model — идентификатор модели;
- probability — вероятность риска;
- prediction — бинарный прогноз;
- threshold — рабочий порог классификации.

## Обработка ошибок

| HTTP-код | Назначение |
|---|---|
| 200 | Успешное выполнение |
| 404 | Признаки объекта не найдены |
| 422 | Ошибка валидации запроса |
| 500 | Некорректные признаки в хранилище |
| 503 | Redis недоступен |

## Контрольный запрос в PowerShell

После запуска API выполнить из корня проекта:

```powershell
$cases = Get-Content artifacts/infrastructure/api_control_cases.json -Raw | ConvertFrom-Json

$body = $cases[0].features | ConvertTo-Json -Depth 10

Invoke-RestMethod -Uri "http://127.0.0.1:8000/predict" -Method Post -ContentType "application/json" -Body $body
```

Для запроса по идентификатору необходимо, чтобы признаки
соответствующего объекта уже присутствовали в Redis.
