<#
.SYNOPSIS
  Перед перемиканням проду: бекап старої бази, репетиція на копії, перевірка render.yaml.
  З -Import: перенесення даних у нову базу (спершу --dry-run, потім за підтвердженням).

.DESCRIPTION
  Адреси баз вводяться в приховане поле (Read-Host -AsSecureString). Вони живуть лише
  у змінних середовища цього процесу під час кроку і потім видаляються. В історію
  PowerShell не потрапляють, бо історія зберігає тільки командні рядки, а в них адрес немає.

  Без -Import:
    1. scripts/backup.py: pg_dump старої бази в backups\ і перевірка, що копія читається;
    2. тимчасовий Postgres у Docker (порт 55432) і scripts/rehearse_import.py на цьому
       дампі: restore -> migrate -> import_legacy --dry-run -> import -> migrate --check;
       контейнер після цього видаляється;
    3. scripts/check_env.py --blueprint render.yaml;
    4. нагадування вимкнути автодеплой старих сервісів (docs/DEPLOY_CHECKLIST.md, крок 2).

  З -Import (після створення Blueprint):
    import_legacy --dry-run зі старої бази в нову; далі справжній імпорт, лише якщо
    надрукувати IMPORT.
  З -Import -Dump <файл|latest> (стару базу вже видалено, дані лише в дампі):
    тимчасовий Postgres у Docker (порт 55433), у нього відновлюється дамп
    (scripts/restore_dump.py), і звідти той самий імпорт. Питає лише адресу НОВОЇ бази.
  З -Restore -Dump <файл|latest> (відкат шляху A):
    відновлює дамп у ПОРОЖНЮ базу, адресу якої питає приховано (нова база для старого
    сервісу). У базу з таблицями відмовляється писати.

.EXAMPLE
  .\scripts\predeploy.ps1
  .\scripts\predeploy.ps1 -Import
  .\scripts\predeploy.ps1 -PgImage postgres:19-alpine   # якщо стара база на PostgreSQL 19
#>
param(
    [switch]$Import,
    [switch]$Restore,
    [string]$Dump = '',
    [switch]$SkipRehearsal,
    [string]$PgImage = 'postgres:18-alpine'
)

. (Join-Path $PSScriptRoot '_common.ps1')
$root = Get-RepoRoot
Set-Location $root
$py = Get-VenvPython $root
if (-not (Test-Path $py)) { throw 'Немає .venv: спершу запусти .\scripts\setup_local.ps1' }

function Resolve-Dump([string]$Value) {
    if ($Value -eq 'latest') {
        $latest = Get-ChildItem (Join-Path $root 'backups') -Filter 'quiz-*.dump' -ErrorAction SilentlyContinue |
            Sort-Object Name | Select-Object -Last 1
        if (-not $latest) { throw 'У backups\ немає жодного quiz-*.dump.' }
        return $latest.FullName
    }
    if (-not $Value -or -not (Test-Path $Value)) { throw "Немає файлу дампа: '$Value' (вкажи -Dump <файл> або -Dump latest)" }
    return (Resolve-Path $Value).Path
}

if ($Restore) {
    $file = Resolve-Dump $Dump
    Write-Title 'Відновлення дампа в порожню базу'
    Write-Host "Дамп: $file"
    Write-Host 'Render -> нова база -> Connect -> External Database URL. Поле приховане.'
    $env:PG_IMAGE = $PgImage
    $env:RESTORE_TARGET_URL = Read-Secret 'External URL бази, у яку відновити'
    try {
        if (-not $env:RESTORE_TARGET_URL) { throw 'Адресу не введено.' }
        Invoke-Native $py @('scripts/restore_dump.py', $file, '--into-env', 'RESTORE_TARGET_URL')
    } finally {
        Remove-Item Env:RESTORE_TARGET_URL, Env:PG_IMAGE -ErrorAction SilentlyContinue
    }
    Write-Host 'Далі: старий сервіс -> Environment -> DATABASE_URL = Internal URL цієї бази.' -ForegroundColor Green
    return
}

if ($Import) {
    $container = $null
    try {
        if ($Dump) {
            Write-Title 'Дамп -> тимчасовий Postgres'
            $Dump = Resolve-Dump $Dump
            Write-Host "Дамп: $Dump"
            # REDUMP_ADMIN_URL: an existing PostgreSQL instead of the container (tests).
            $admin = $env:REDUMP_ADMIN_URL
            if (-not $admin) {
                if (-not (Test-Tool 'docker')) { throw 'Потрібен Docker.' }
                $container = 'qn-dump'
                Invoke-Capture docker @('rm', '-f', $container) | Out-Null
                Invoke-Native docker @('run', '-d', '--name', $container, '-p', '55433:5432',
                    '-e', 'POSTGRES_PASSWORD=restore', $PgImage)
                $deadline = (Get-Date).AddSeconds(60)
                do { $ready = (Invoke-Capture docker @('exec', $container, 'pg_isready', '-U', 'postgres', '-q')).Code -eq 0; Start-Sleep -Seconds 1 }
                while (-not $ready -and (Get-Date) -lt $deadline)
                Start-Sleep -Seconds 2   # the image restarts the server once after initdb
                $admin = 'postgresql://postgres:restore@localhost:55433/postgres'
            }
            $env:REDUMP_ADMIN_URL = $admin
            $env:PG_IMAGE = $PgImage
            Invoke-Native $py @('scripts/restore_dump.py', $Dump)
            $old = $admin -replace '/[^/]*$', '/qn_dump_source'
        } else {
            Write-Title 'Перенесення даних: стара база -> quiz-night-db'
            Write-Host 'Render -> база -> Connect -> External Database URL. Поля приховані.'
            $old = Read-Secret 'External URL СТАРОЇ бази'
        }
        $new = Read-Secret 'External URL НОВОЇ бази (quiz-night-db)'
        if (-not $old -or -not $new) { throw 'Потрібні обидві адреси.' }
        if ($old -eq $new) { throw 'Це та сама база. Друга адреса — від quiz-night-db.' }
        $env:LEGACY_DATABASE_URL = $old
        $env:DATABASE_URL = $new
        $env:DJANGO_SETTINGS_MODULE = 'config.settings.dev'
        Push-Location backend
        try {
            Write-Title 'Пробний прогін (--dry-run): нічого не записується'
            Invoke-Native $py @('manage.py', 'import_legacy', '--dry-run')
            Write-Host ''
            $answer = Read-Host 'Звіт вище в порядку? Надрукуй IMPORT, щоб перенести дані (інше — скасувати)'
            if ($answer -cne 'IMPORT') { Write-Host 'Скасовано. Нічого не змінено.'; return }
            Write-Title 'Імпорт'
            Invoke-Native $py @('manage.py', 'import_legacy')
        } finally { Pop-Location }
    } finally {
        Remove-Item Env:LEGACY_DATABASE_URL, Env:DATABASE_URL, Env:DJANGO_SETTINGS_MODULE, Env:REDUMP_ADMIN_URL, Env:PG_IMAGE -ErrorAction SilentlyContinue
        $old = $null; $new = $null
        if ($container) { Invoke-Capture docker @('rm', '-f', $container) | Out-Null }
    }
    Write-Host ''
    Write-Host 'Далі: смоук-гра на проді (docs/DEPLOY_CHECKLIST.md).' -ForegroundColor Green
    return
}

$env:PG_IMAGE = $PgImage
try {
    Write-Title '1. Бекап старої бази'
    Write-Host 'Render -> стара база -> Connect -> External Database URL. Поле приховане.'
    $url = Read-Secret 'External URL СТАРОЇ бази'
    if (-not $url) { throw 'Адресу не введено.' }
    $env:BACKUP_DATABASE_URL = $url
    try {
        $run = Invoke-Capture $py @('scripts/backup.py')
        $output = $run.Output
        Write-Host $output
        if ($run.Code -ne 0) { throw 'бекап не вдався (деталі вище)' }
    } finally {
        Remove-Item Env:BACKUP_DATABASE_URL -ErrorAction SilentlyContinue
        $url = $null
    }
    $dump = [regex]::Match($output, 'OK: (.+?\.dump)').Groups[1].Value
    if (-not $dump) { throw 'не знайшла шлях до дампу у виводі backup.py' }

    if (-not $SkipRehearsal) {
        Write-Title '2. Репетиція на копії (тимчасовий Postgres у Docker)'
        if (-not (Test-Tool 'docker')) { throw 'Потрібен Docker (або -SkipRehearsal).' }
        $name = 'qn-rehearsal'
        Invoke-Capture docker @('rm', '-f', $name) | Out-Null
        try {
            Invoke-Native docker @('run', '-d', '--name', $name, '-p', '55432:5432',
                '-e', 'POSTGRES_PASSWORD=rehearsal', $PgImage)
            $deadline = (Get-Date).AddSeconds(60)
            do { $ready = (Invoke-Capture docker @('exec', $name, 'pg_isready', '-U', 'postgres', '-q')).Code -eq 0; Start-Sleep -Seconds 1 }
            while (-not $ready -and (Get-Date) -lt $deadline)
            Start-Sleep -Seconds 2   # the image restarts the server once after initdb
            Invoke-Native $py @('scripts/rehearse_import.py', $dump)
        } finally {
            Invoke-Capture docker @('rm', '-f', $name) | Out-Null
        }
    }

    Write-Title '3. render.yaml'
    Invoke-Native $py @('scripts/check_env.py', '--blueprint', 'render.yaml')
} finally {
    Remove-Item Env:PG_IMAGE -ErrorAction SilentlyContinue
}

Write-Title '4. Перед push'
Write-Host 'Вимкни автодеплой СТАРИХ сервісів, інакше push перезбере їх новим кодом:' -ForegroundColor Yellow
Write-Host '  Render -> старий вебсервіс -> Settings -> Auto-Deploy -> Off'
Write-Host '  Vercel -> проєкт -> Settings -> Git -> Ignored Build Step -> Don''t build anything'
Write-Host 'Потім: docs/DEPLOY_CHECKLIST.md, крок 3.'
