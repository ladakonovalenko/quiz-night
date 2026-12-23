<#
.SYNOPSIS
  Усе, що перевіряє CI, плюс Docker і смоук-гра — локально. У кінці: «можна пушити» або що впало.

.DESCRIPTION
  Кроки (кожен окремо; падіння одного не зупиняє решту, у кінці — зведення):
    бекенд: ruff, ruff format, mypy (застосунок і scripts/), pytest з Postgres і Redis;
    фронтенд: oxlint, tsc, vitest з порогами покриття, build, npm audit;
    render.yaml: scripts/check_env.py --blueprint;
    docker compose (dev): api, worker, beat -> смоук-гра;
    Playwright: усі E2E (Vite і preview-білд піднімає сам Playwright);
    docker-compose.prod.yml: config і build;
    образ для Render (кореневий Dockerfile): контейнер із поганими змінними не стартує;
    той самий образ поруч із Postgres 18 і Redis -> смоук-гра.
  Тимчасові контейнери (qn-verify-*) після себе прибирає. Dev-стек compose лишає працювати.

.EXAMPLE
  .\scripts\verify_local.ps1
  .\scripts\verify_local.ps1 -SkipDocker      # без Docker: лише бекенд і фронтенд
#>
param([switch]$SkipDocker, [switch]$SkipE2E)

. (Join-Path $PSScriptRoot '_common.ps1')
$root = Get-RepoRoot
Set-Location $root
$py = Get-VenvPython $root
if (-not (Test-Path $py)) { throw 'Немає .venv: спершу запусти .\scripts\setup_local.ps1' }

$results = New-Object System.Collections.Generic.List[object]
function Step([string]$Name, [scriptblock]$Body) {
    Write-Title $Name
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $ok = $true; $why = ''
    try { & $Body } catch { $ok = $false; $why = $_.Exception.Message; Write-Host $why -ForegroundColor Red }
    $results.Add([pscustomobject]@{ Step = $Name; Ok = $ok; Seconds = [int]$watch.Elapsed.TotalSeconds; Why = $why })
}
function Wait-Http([string]$Url, [int]$Seconds = 90) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -eq 200) { return }
        } catch { Start-Sleep -Seconds 1 }
    }
    throw "$Url не відповів 200 за $Seconds с"
}

# ---------- без Docker ----------
$dockerOk = (-not $SkipDocker) -and (Test-Tool 'docker')
if ($dockerOk) {
    Step 'Postgres і Redis (docker compose)' {
        Invoke-Native docker @('compose', 'up', '-d', '--wait', 'postgres', 'redis')
    }
}

Step 'Бекенд: ruff, формат, mypy' {
    Push-Location backend
    try {
        Invoke-Native $py @('-m', 'ruff', 'check', '.', '../scripts')
        Invoke-Native $py @('-m', 'ruff', 'format', '--check', '.', '../scripts')
        Invoke-Native $py @('-m', 'mypy')
        Invoke-Native $py @('-m', 'mypy', '../scripts')
    } finally { Pop-Location }
}

Step 'Бекенд: pytest (Postgres і Redis)' {
    Push-Location backend
    $env:REQUIRE_REDIS = '1'
    try { Invoke-Native $py @('-m', 'pytest', '-q', '-p', 'no:cacheprovider') }
    finally { Remove-Item Env:REQUIRE_REDIS -ErrorAction SilentlyContinue; Pop-Location }
}

Step 'Фронтенд: lint, tsc, vitest з покриттям, build, npm audit' {
    Push-Location frontend
    try {
        Invoke-Native npm @('run', 'lint')
        Invoke-Native npx @('tsc', '-b')
        Invoke-Native npm @('run', 'test:coverage')
        Invoke-Native npm @('run', 'build')
        Invoke-Native npm @('audit', '--audit-level=low')
    } finally { Pop-Location }
}

Step 'render.yaml (check_env --blueprint)' {
    Invoke-Native $py @('scripts/check_env.py', '--blueprint', 'render.yaml')
}

if ($dockerOk) {
    Step 'docker compose (dev): api, worker, beat і смоук-гра' {
        Invoke-Native docker @('compose', 'up', '-d', '--build', '--wait', 'api', 'worker', 'beat')
        Wait-Http 'http://localhost:8000/ready'
        Invoke-Native $py @('scripts/smoke_game.py', '--base', 'http://localhost:8000', '--register',
            '--no-app', '--origin', 'http://localhost:5173')
    }

    if (-not $SkipE2E) {
        Step 'Playwright: усі E2E' {
            Push-Location frontend
            try { Invoke-Native npx @('playwright', 'test', '--reporter=line') } finally { Pop-Location }
        }
    }

    Step 'docker-compose.prod.yml: config і build' {
        Invoke-Native docker @('compose', '-f', 'docker-compose.prod.yml', '--env-file', '.env.example', 'config', '--quiet')
        Invoke-Native docker @('compose', '-f', 'docker-compose.prod.yml', '--env-file', '.env.example', 'build')
    }

    Step 'Образ для Render: погані змінні зупиняють старт до міграцій' {
        Invoke-Native docker @('build', '-t', 'quiz-night:local', '.')
        $run = Invoke-Capture docker @('run', '--rm', '-e', 'APP_ENV=prod', '-e', 'RUN_MIGRATIONS=1', 'quiz-night:local')
        $out = $run.Output
        Write-Host $out
        if ($run.Code -eq 0) { throw 'контейнер стартував із поганими змінними' }
        if ($out -notmatch 'JWT_SECRET must be set in production') { throw 'немає назви змінної у виводі' }
        if ($out -match 'Applying database migrations') { throw 'міграції почались до перевірки' }
    }

    Step 'Образ для Render + Postgres 18 + Redis: смоук-гра' {
        $names = @('qn-verify-web', 'qn-verify-db', 'qn-verify-kv')
        try {
            Invoke-Capture docker (@('rm', '-f') + $names) | Out-Null
            Invoke-Capture docker @('network', 'rm', 'qn-verify') | Out-Null
            Invoke-Native docker @('network', 'create', 'qn-verify')
            Invoke-Native docker @('run', '-d', '--name', 'qn-verify-db', '--network', 'qn-verify',
                '-e', 'POSTGRES_USER=quiz', '-e', 'POSTGRES_PASSWORD=verify-only', '-e', 'POSTGRES_DB=quiz',
                'postgres:18-alpine')
            Invoke-Native docker @('run', '-d', '--name', 'qn-verify-kv', '--network', 'qn-verify', 'redis:7-alpine')
            $deadline = (Get-Date).AddSeconds(60)
            do { $ready = (Invoke-Capture docker @('exec', 'qn-verify-db', 'pg_isready', '-U', 'quiz', '-q')).Code -eq 0; Start-Sleep -Seconds 1 }
            while (-not $ready -and (Get-Date) -lt $deadline)
            # Secrets for this run only, generated here, passed by name (-e NAME) from this
            # process's environment: they are not on the command line.
            $env:JWT_SECRET = [Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Maximum 256 }))
            $env:DJANGO_SECRET_KEY = [Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Maximum 256 }))
            Invoke-Native docker @('run', '-d', '--name', 'qn-verify-web', '--network', 'qn-verify',
                '-p', '18080:10000', '-e', 'PORT=10000', '-e', 'APP_ENV=prod',
                '-e', 'JWT_SECRET', '-e', 'DJANGO_SECRET_KEY',
                '-e', 'DATABASE_URL=postgresql://quiz:verify-only@qn-verify-db:5432/quiz',
                '-e', 'REDIS_URL=redis://qn-verify-kv:6379', '-e', 'STATE_STORE=redis',
                '-e', 'RUN_MIGRATIONS=1', '-e', 'TRUSTED_PROXY_HOPS=1', '-e', 'LOG_FORMAT=json',
                '-e', 'BACKGROUND_TASKS=inline',
                '-e', 'ALLOWED_HOSTS=localhost', '-e', 'FRONTEND_ORIGIN=https://localhost:18080',
                'quiz-night:local')
            Wait-Http 'http://localhost:18080/ready' 120
            Invoke-Native $py @('scripts/smoke_game.py', '--base', 'http://localhost:18080', '--register', '--behind-proxy')
        } catch {
            $logs = (Invoke-Capture docker @('logs', '--tail', '40', 'qn-verify-web')).Output
            Write-Host $logs
            throw
        } finally {
            Remove-Item Env:JWT_SECRET, Env:DJANGO_SECRET_KEY -ErrorAction SilentlyContinue
            Invoke-Capture docker (@('rm', '-f') + $names) | Out-Null
            Invoke-Capture docker @('network', 'rm', 'qn-verify') | Out-Null
        }
    }
} else {
    $results.Add([pscustomobject]@{ Step = 'Docker, смоук-гра, E2E'; Ok = $false; Seconds = 0; Why = 'Docker не знайдено або -SkipDocker' })
}

# ---------- зведення ----------
Write-Title 'Зведення'
foreach ($r in $results) {
    $mark = if ($r.Ok) { '✅' } else { '❌' }
    Write-Host ("{0} {1} ({2} с){3}" -f $mark, $r.Step, $r.Seconds, $(if ($r.Why) { " — $($r.Why)" } else { '' }))
}
$failed = @($results | Where-Object { -not $_.Ok })
Write-Host ''
if ($failed.Count -eq 0) {
    Write-Host '✅ можна пушити' -ForegroundColor Green
    exit 0
}
Write-Host "❌ не пуш: впало $($failed.Count) — $(($failed | ForEach-Object { $_.Step }) -join '; ')" -ForegroundColor Red
exit 1
