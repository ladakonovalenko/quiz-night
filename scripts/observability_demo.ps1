<#
.SYNOPSIS
  Піднімає профіль "observability" (Prometheus + Grafana) поруч із застосунком і,
  за бажанням, дає навантаження Locust, щоб на дашборді були живі дані.

.DESCRIPTION
  1. docker compose --profile observability up -d --build
  2. чекає, доки відповідять API (/ready), Prometheus (/-/ready) і Grafana (/api/health);
  3. з -Load: Locust, 30 команд в одній грі (у межах стандартних лімітів dev),
     -Rounds разів поспіль; потрібен loadtest/requirements.txt у .venv;
  4. друкує адреси й імена файлів для скріншотів у docs/img/.

  Нічого не публікує назовні: порти 9090 і 3000 відкриті лише на 127.0.0.1.
  Зупинити: docker compose --profile observability down

.EXAMPLE
  .\scripts\observability_demo.ps1 -Load -Rounds 2
#>
[CmdletBinding()]
param(
    [switch]$Load,
    [ValidateRange(1, 10)][int]$Rounds = 1
)

. (Join-Path $PSScriptRoot '_common.ps1')
$root = Get-RepoRoot
Set-Location $root

if (-not (Test-Tool 'docker')) { throw 'Docker не знайдено. Встанови Docker Desktop і запусти скрипт знову.' }

Write-Title 'Запуск: застосунок + Prometheus + Grafana'
Invoke-Native docker @('compose', '--profile', 'observability', 'up', '-d', '--build')

function Wait-Url([string]$Name, [string]$Url, [int]$Seconds = 120) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($response.StatusCode -eq 200) { Write-Host "  $Name готовий"; return }
        } catch { Write-Verbose "$Name ще не відповідає: $($_.Exception.Message)" }
        Start-Sleep -Seconds 2
    }
    throw "$Name не відповів за $Seconds с ($Url). Подивись: docker compose logs"
}

Wait-Url 'API' 'http://127.0.0.1:8000/ready'
Wait-Url 'Prometheus' 'http://127.0.0.1:9090/-/ready'
Wait-Url 'Grafana' 'http://127.0.0.1:3000/api/health'

if ($Load) {
    $python = Get-VenvPython $root
    if (-not (Test-Path $python)) { throw 'Немає .venv. Спершу: .\scripts\setup_local.ps1' }
    if ((Invoke-Capture $python @('-c', 'import locust')).Code -ne 0) {
        throw "Locust не встановлено. Виконай: $python -m pip install -r loadtest\requirements.txt"
    }
    for ($round = 1; $round -le $Rounds; $round++) {
        Write-Title "Навантаження $round/${Rounds}: 30 команд, 8 питань"
        Invoke-Native $python @('-m', 'locust', '-f', 'loadtest/locustfile.py', '--headless',
            '-u', '30', '-r', '10', '--host', 'http://127.0.0.1:8000', '--run-time', '6m',
            '--questions', '8', '--answer-time', '10', '--teams-per-game', '30', '--only-summary')
        # Стандартний ліміт: 60 приєднань за хвилину з однієї IP.
        if ($round -lt $Rounds) { Start-Sleep -Seconds 65 }
    }
}

Write-Title 'Готово'
Write-Host '  Grafana:    http://localhost:3000/d/quiz-night  (перегляд без входу; admin - пароль з .env)'
Write-Host '  Prometheus: http://localhost:9090/alerts'
Write-Host '  Скріншоти для docs/img/: grafana-dashboard.png (увесь дашборд, останні 30 хв),'
Write-Host '                           grafana-latency.png (панелі HTTP і WebSocket latency).'
Write-Host '  Зупинити:   docker compose --profile observability down'
