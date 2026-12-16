$ErrorActionPreference = "Stop"

# Переход в корневую директорию проекта.
Set-Location $PSScriptRoot

# Уникальное имя тестовой инфраструктуры.
$runId = Get-Date -Format "yyyyMMdd-HHmmss"
$projectName = "student-block6-$runId"

# Параметры исключительно тестовой среды.
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString("N")
$env:BLOCK6_IMAGE_TAG = "${projectName}-streaming:coverage"

# Директория отчетов.
$evidence = Join-Path $PSScriptRoot "reports\streaming"

# Сохраняем предыдущие результаты при повторном запуске.
if (Test-Path $evidence) {Move-Item $evidence "${evidence}_previous_$runId"}

New-Item -ItemType Directory -Path $evidence -Force | Out-Null

# Параметры Docker Compose.
$composeArgs = @("-p", $projectName, "-f", "deployment/docker-compose.block6.yml")

# Функция выполнения команд с сохранением отчетов.
function Invoke-Compose {
    param([string]$LogName, [string[]]$CommandArgs)
    $oldPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        & docker compose @composeArgs @CommandArgs 2>&1 |
            ForEach-Object { "$_" } |
            Tee-Object -FilePath (Join-Path $evidence $LogName)
        $exitCode = $LASTEXITCODE
    }
    finally {$ErrorActionPreference = $oldPreference}

    if ($exitCode -ne 0) {throw "Docker command failed: $CommandArgs"}
}

try {
    Write-Host "============================================"
    Write-Host "BLOCK 6. STREAMING INTEGRATION TEST"
    Write-Host "============================================"

    # 1. Проверяем доступность Docker.
    docker info --format "{{.ServerVersion}}"

    if ($LASTEXITCODE -ne 0) {throw "Docker Desktop is not running."}

    # 2. Проверяем конфигурацию.
    Invoke-Compose -LogName "compose_validation.log" `
        -CommandArgs @("config", "--quiet")

    # 3. Собираем образ для тестирования.
    Invoke-Compose -LogName "docker_build.log" `
        -CommandArgs @("build", "consumer")

    # 4. Запускаем тестовые хранилища и Kafka.
    Invoke-Compose -LogName "infrastructure_start.log" `
        -CommandArgs @("up", "-d", "postgres", "redis", "kafka")

    # 5. Загружаем демонстрационные данные.
    Invoke-Compose -LogName "load_sample.log" `
        -CommandArgs @("run", "--rm", "load-sample")

    # 6. Запускаем Kafka Consumer.
    Invoke-Compose -LogName "consumer_start.log" `
        -CommandArgs @("up", "-d", "consumer")

    # 7. Отправляем исторические признаки в Kafka.
    Invoke-Compose -LogName "producer.log" `
        -CommandArgs @("run", "--rm", "producer")

    # 8. Определяем ожидаемое количество событий.
    $expectedRows = @(Import-Csv "data/samples/streaming_features.csv").Count

    Write-Host "Expected events: $expectedRows"

    # 9. Ожидаем завершения обработки сообщений.
    $lagIsZero = $false

    for ($attempt = 1; $attempt -le 120; $attempt++) {

        $oldPreference = $ErrorActionPreference
        $ErrorActionPreference = "Continue"

        try {
            $lagText = @(
                & docker compose @composeArgs exec -T kafka `
                    /opt/kafka/bin/kafka-consumer-groups.sh `
                    --bootstrap-server kafka:29092 `
                    --describe `
                    --group feature-store-v1 2>&1 |
                    ForEach-Object { "$_" }
            )

            $lagExitCode = $LASTEXITCODE
        }
        finally {$ErrorActionPreference = $oldPreference}

        $lagText |
            Out-File (Join-Path $evidence "kafka_lag.log") `
                -Encoding utf8

        # Разбираем данные по партициям.
        $lagRows = @(
            $lagText | ForEach-Object {
                if ($_ -match '^\s*feature-store-v1\s+student\.features\.v1\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)') {
                    [PSCustomObject]@{
                        Partition = [int]$Matches[1]
                        CurrentOffset = [long]$Matches[2]
                        EndOffset = [long]$Matches[3]
                        Lag = [long]$Matches[4]
                    }
                }
            }
        )

        if ($lagExitCode -eq 0 -and $lagRows.Count -eq 3) {

            $totalLag = (
                $lagRows | Measure-Object -Property Lag -Sum
            ).Sum

            $totalEvents = (
                $lagRows |
                Measure-Object -Property EndOffset -Sum
            ).Sum

            Write-Host "Attempt $attempt - LAG: $totalLag"

            if (
                $totalLag -eq 0 -and
                $totalEvents -eq $expectedRows
            ) {
                $lagIsZero = $true
                break
            }
        }

        Start-Sleep -Seconds 3
    }

    if (-not $lagIsZero) {throw "Kafka processing did not reach zero lag."}

    # Сохраняем результаты по партициям.
    $lagRows |
        Export-Csv (Join-Path $evidence "kafka_offsets.csv") `
            -NoTypeInformation -Encoding UTF8

    # 10. Проверяем согласованность PostgreSQL и Redis.
    Invoke-Compose -LogName "streaming_verification.log" `
        -CommandArgs @(
            "run", "--rm", "verify-streaming"
        )

    # 11. Корректно останавливаем Consumer.
    # SIGINT позволяет завершить работу Python и сохранить файл покрытия.
    $consumerId = (
        docker compose @composeArgs ps -q consumer
    ).Trim()

    if (-not $consumerId) {
        throw "Consumer container was not found."
    }

    Invoke-Compose -LogName "consumer_stop.log" `
        -CommandArgs @("kill", "-s", "SIGINT", "consumer")

    $consumerExit = (docker wait $consumerId).Trim()

    if ($LASTEXITCODE -ne 0 -or $consumerExit -ne "0") {
        throw "Consumer did not complete successfully."
    }

    # 12. Сохраняем журнал работы Consumer.
    Invoke-Compose -LogName "consumer.log" `
        -CommandArgs @("logs", "--no-color", "consumer")

    # 13. Проверяем отчет согласованности.
    $reportPath = Join-Path $evidence "streaming_check.json"

    $report = Get-Content $reportPath -Raw |
        ConvertFrom-Json

    if (
        $report.status -ne "OK" -or
        $report.mismatched_entities -ne 0 -or
        $report.missing_keys -ne 0 -or
        $report.extra_keys -ne 0
    ) {
        throw "Storage consistency verification failed."
    }

    # 14. Проверяем файлы покрытия.
    $coverageFiles = @(Get-ChildItem $evidence -Force -File `
            -Filter ".coverage.*")

    if ($coverageFiles.Count -lt 4) {throw "Expected coverage files for four streaming scripts."}

    # Создаем копии с обычными именами для ZIP-архива.
    $index = 0

    foreach ($file in $coverageFiles) {
        $index++
        Copy-Item $file.FullName (
            Join-Path $evidence "coverage_docker_$index.dat"
        )
    }

    # 15. Формируем архив результатов.
    $archivePath = Join-Path (
        $PSScriptRoot
    ) "block6_streaming_evidence.zip"

    Compress-Archive `
        -Path (Join-Path $evidence "*") `
        -DestinationPath $archivePath `
        -Force

    Write-Host "============================================"
    Write-Host "INTEGRATION TEST COMPLETED SUCCESSFULLY"
    Write-Host "Events: $expectedRows"
    Write-Host "Kafka LAG: 0"
    Write-Host "Matching entities: $($report.matching_entities)"
    Write-Host "Coverage files: $($coverageFiles.Count)"
    Write-Host "Archive: $archivePath"
    Write-Host "============================================"
}
finally {
    # Удаляем только контейнеры и временные тома
    # созданной тестовой инфраструктуры.
    & docker compose @composeArgs down --volumes
}
