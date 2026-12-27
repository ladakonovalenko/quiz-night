<#
.SYNOPSIS
  Quiz Night з нуля на Windows: інструменти, .env із секретами, Docker Compose, ведуча й демо-квіз.

.DESCRIPTION
  1. Перевіряє Git, Python 3.12, Node.js 22.22+, WSL, Docker Desktop і Docker Compose 2.24+.
     Чого бракує, пропонує встановити через winget (питає перед кожним встановленням).
     Після встановлення просить відкрити новий термінал (PATH) і зупиняється.
  2. Створює або доповнює .env (scripts/make_env.py): секрети генеруються тут і ніде
     не друкуються. Наявні значення не змінює.
  3. docker compose --profile web up -d --build: Postgres, Redis, API, Celery, застосунок.
  4. Чекає /ready і застосунок, виконує міграції.
  5. Питає e-mail і пароль ведучої (пароль приховано) і створює демо-квіз (scripts/seed.py).
  6. Друкує адреси.

  Повторний запуск безпечний: нічого вже налаштованого не ламає.

.PARAMETER Lan
  Дозволити телефонам у тій самій Wi-Fi-мережі: IP ноутбука додається в .env.
.PARAMETER LanIp
  Вказати IP вручну (якщо автоматично визначився не той).
.PARAMETER CheckOnly
  Лише показати, що встановлено і чого бракує. Нічого не встановлює й не запускає.
.PARAMETER NoInstall
  Не пропонувати winget (якщо чогось бракує, лише сказати, що саме).
.PARAMETER NoSeed
  Не створювати ведучу й демо-квіз.

.EXAMPLE
  Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
  .\scripts\bootstrap_windows.ps1
.EXAMPLE
  .\scripts\bootstrap_windows.ps1 -Lan
#>
[CmdletBinding()]
param(
    [switch]$Lan,
    [string]$LanIp = '',
    [switch]$CheckOnly,
    [switch]$NoInstall,
    [switch]$NoSeed
)

. (Join-Path $PSScriptRoot '_common.ps1')
$root = Get-RepoRoot
Set-Location $root

$MinNode = [version]'22.22.0'
$MinCompose = [version]'2.24.0'
$Packages = @{
    git    = @{ Id = 'Git.Git'; Name = 'Git' }
    python = @{ Id = 'Python.Python.3.12'; Name = 'Python 3.12' }
    node   = @{ Id = 'OpenJS.NodeJS.22'; Name = 'Node.js 22' }
    docker = @{ Id = 'Docker.DockerDesktop'; Name = 'Docker Desktop' }
}

function Get-VersionFrom([string]$Text) {
    # "v22.23.1", "git version 2.47.1.windows.2", "Python 3.12.10", "2.40.3-desktop.1"
    if ($Text -match '(\d+)\.(\d+)\.(\d+)') { return [version]"$($Matches[1]).$($Matches[2]).$($Matches[3])" }
    return $null
}

function Get-ToolReport {
    $report = [ordered]@{}

    $gitOk = $false
    $gitText = 'не знайдено'
    if (Test-Tool 'git') {
        $result = Invoke-Capture git @('--version')
        $gitOk = ($result.Code -eq 0)
        $gitText = $result.Output
    }
    $report.git = [pscustomobject]@{ Ok = $gitOk; Text = $gitText }

    $pythonText = 'не знайдено'
    $pythonOk = $false
    try {
        $python = @(Get-SystemPython)
        $extra = @()
        if ($python.Count -gt 1) { $extra = $python[1..($python.Count - 1)] }
        $result = Invoke-Capture $python[0] ($extra + @('--version'))
        $version = Get-VersionFrom $result.Output
        $pythonText = $result.Output
        $pythonOk = ($null -ne $version -and $version.Major -eq 3 -and $version.Minor -eq 12)
        if (-not $pythonOk) { $pythonText = "$($result.Output) (потрібен 3.12)" }
    } catch { $pythonText = 'Python 3.12 не знайдено' }
    $report.python = [pscustomobject]@{ Ok = $pythonOk; Text = $pythonText }

    $nodeOk = $false
    $nodeText = 'не знайдено'
    if (Test-Tool 'node') {
        $result = Invoke-Capture node @('--version')
        $version = Get-VersionFrom $result.Output
        $nodeOk = ($null -ne $version -and $version -ge $MinNode)
        $nodeText = if ($nodeOk) { $result.Output } else { "$($result.Output) (потрібен $MinNode або новіший)" }
    }
    $report.node = [pscustomobject]@{ Ok = $nodeOk; Text = $nodeText }

    $wslOk = $true
    $wslText = 'не потрібен (не Windows)'
    if ($script:OnWindows) {
        $wslOk = (Test-Tool 'wsl') -and ((Invoke-Capture wsl @('--status')).Code -eq 0)
        $wslText = if ($wslOk) { 'встановлено' } else { 'не встановлено або не ввімкнено' }
    }
    $report.wsl = [pscustomobject]@{ Ok = $wslOk; Text = $wslText }

    $dockerOk = $false
    $dockerText = 'не знайдено'
    if (Test-Tool 'docker') {
        $dockerOk = $true
        $dockerText = (Invoke-Capture docker @('--version')).Output
    }
    $report.docker = [pscustomobject]@{ Ok = $dockerOk; Text = $dockerText }

    $composeOk = $false
    $composeText = 'не знайдено'
    if ($dockerOk) {
        $result = Invoke-Capture docker @('compose', 'version', '--short')
        $version = Get-VersionFrom $result.Output
        $composeOk = ($result.Code -eq 0 -and $null -ne $version -and $version -ge $MinCompose)
        $composeText = if ($composeOk) { $result.Output } else { "$($result.Output) (потрібен $MinCompose або новіший: онови Docker Desktop)" }
    }
    $report.compose = [pscustomobject]@{ Ok = $composeOk; Text = $composeText }
    return $report
}

function Show-Report($Report) {
    foreach ($name in $Report.Keys) {
        $item = $Report[$name]
        $mark = if ($item.Ok) { '[ok]   ' } else { '[немає]' }
        $color = if ($item.Ok) { 'Green' } else { 'Yellow' }
        Write-Host ("  {0} {1,-8} {2}" -f $mark, $name, $item.Text) -ForegroundColor $color
    }
}

function Confirm-Step([string]$Question) {
    $answer = Read-Host "$Question [y/N]"
    return ($answer -match '^(y|yes|т|так)$')
}

function Install-WingetPackage([string]$Key) {
    $package = $Packages[$Key]
    if (-not (Confirm-Step "Встановити $($package.Name) через winget ($($package.Id))?")) { return $false }
    Invoke-Native winget @('install', '--id', $package.Id, '--exact', '--source', 'winget',
        '--accept-package-agreements', '--accept-source-agreements')
    return $true
}

function Wait-DockerEngine([int]$Seconds = 180) {
    if ((Invoke-Capture docker @('info')).Code -eq 0) { return $true }
    $desktop = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
    if ($script:OnWindows -and (Test-Path $desktop)) {
        Write-Host 'Запускаю Docker Desktop (перший запуск може тривати кілька хвилин)...'
        Start-Process -FilePath $desktop
    }
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 5
        if ((Invoke-Capture docker @('info')).Code -eq 0) { return $true }
    }
    return $false
}

function Wait-Url([string]$Name, [string]$Url, [int]$Seconds) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
            if ($response.StatusCode -eq 200) { Write-Host "  $Name відповідає ($Url)"; return }
        } catch { Write-Verbose "$Name ще не відповідає: $($_.Exception.Message)" }
        Start-Sleep -Seconds 3
    }
    throw "$Name не відповів за $Seconds с ($Url). Подивись: docker compose logs"
}

function Find-LanIp {
    if (-not (Get-Command Get-NetIPAddress -ErrorAction SilentlyContinue)) { return '' }
    $candidates = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object {
            $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and
            $_.InterfaceAlias -notmatch 'vEthernet|WSL|Docker|Loopback|VirtualBox|VMware'
        })
    $wifi = @($candidates | Where-Object { $_.InterfaceAlias -match 'Wi-?Fi|Wireless|Бездрот' })
    if ($wifi.Count -gt 0) { return $wifi[0].IPAddress }
    if ($candidates.Count -gt 0) { return $candidates[0].IPAddress }
    return ''
}

function Get-PortUser([int]$Port) {
    # Who holds this port on the computer, or '' when it is free or one of ours.
    $names = @((Invoke-Capture docker @('ps', '--filter', "publish=$Port", '--format', '{{.Names}}')).Output -split "`r?`n" |
            Where-Object { $_ })
    $others = @($names | Where-Object { $_ -notmatch '^quiz-night-' })
    if ($others.Count -gt 0) { return "Docker-контейнер $($others[0])" }
    if ($names.Count -gt 0) { return '' }
    $listener = $null
    try {
        $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Any, $Port)
        $listener.Start()
        return ''
    } catch {
        $process = ''
        if (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue) {
            $owner = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($owner) { $process = (Get-Process -Id $owner.OwningProcess -ErrorAction SilentlyContinue).ProcessName }
        }
        if ($process) { return "програма $process" }
        return 'інша програма'
    } finally {
        if ($listener) { $listener.Stop() }
    }
}

function Get-EnvValue([string]$Key, [string]$Default) {
    $line = Select-String -Path (Join-Path $root '.env') -Pattern "^$Key=(.*)$" | Select-Object -First 1
    if ($line -and $line.Matches[0].Groups[1].Value.Trim()) { return $line.Matches[0].Groups[1].Value.Trim() }
    return $Default
}

# ---------------------------------------------------------------- 1. tools
Write-Title 'Інструменти'
$report = Get-ToolReport
Show-Report $report
if ($CheckOnly) { return }

$missing = @($report.Keys | Where-Object { -not $report[$_].Ok })
if ($missing.Count -gt 0) {
    if ($missing -contains 'wsl') {
        Write-Host ''
        Write-Host 'WSL 2 не ввімкнено. Відкрий PowerShell від імені адміністратора і виконай:' -ForegroundColor Yellow
        Write-Host '  wsl --install'
        Write-Host 'Потім перезавантаж комп''ютер і запусти цей скрипт знову.'
        exit 1
    }
    $installable = @($missing | Where-Object { $Packages.ContainsKey($_) })
    if ($missing -contains 'compose' -and $installable -notcontains 'docker' -and $report.docker.Ok) {
        Write-Host 'Docker Compose застарий: онови Docker Desktop (Settings -> Software updates) або winget upgrade Docker.DockerDesktop.' -ForegroundColor Yellow
        exit 1
    }
    if ($NoInstall -or -not (Test-Tool 'winget')) {
        if (-not (Test-Tool 'winget')) { Write-Host 'winget не знайдено: встанови відсутнє з сайтів (docs/QUICKSTART_WINDOWS.md, розділ 2).' -ForegroundColor Yellow }
        Write-Host "Бракує: $($missing -join ', '). Встанови й запусти скрипт знову." -ForegroundColor Yellow
        exit 1
    }
    $installed = $false
    foreach ($key in $installable) {
        if (Install-WingetPackage -Key $key) { $installed = $true }
    }
    if ($installed) {
        Write-Host ''
        Write-Host 'Встановлено. Закрий цей термінал, відкрий новий (щоб оновився PATH) і запусти скрипт знову.' -ForegroundColor Green
        if ($installable -contains 'docker') {
            Write-Host 'Після Docker Desktop: перезавантаж комп''ютер, запусти Docker Desktop і прийми умови.'
        }
        exit 0
    }
    Write-Host "Бракує: $($missing -join ', '). Без них далі не можна." -ForegroundColor Yellow
    exit 1
}

Write-Title 'Docker Engine'
if (-not (Wait-DockerEngine)) {
    throw 'Docker не відповідає. Запусти Docker Desktop, дочекайся «Engine running» і запусти скрипт знову.'
}
Write-Host '  Docker працює'

# ---------------------------------------------------------------- 2. .env
Write-Title '.env'
$python = @(Get-SystemPython)
$pyExtra = @()
if ($python.Count -gt 1) { $pyExtra = $python[1..($python.Count - 1)] }
$envExisted = Test-Path (Join-Path $root '.env')
$makeEnvArgs = $pyExtra + @((Join-Path $root 'scripts\make_env.py'))
if ($Lan -or $LanIp) {
    if (-not $LanIp) { $LanIp = Find-LanIp }
    if (-not $LanIp) { throw 'Не вдалося визначити IP у Wi-Fi-мережі. Подивись його в ipconfig і передай -LanIp 192.168.x.x' }
    Write-Host "  IP ноутбука в мережі: $LanIp"
    $makeEnvArgs += @('--lan-ip', $LanIp)
}
$made = Invoke-Capture $python[0] $makeEnvArgs
Write-Host "  $($made.Output)"
if ($made.Code -ne 0) { throw 'scripts/make_env.py не зміг створити .env (повідомлення вище).' }
# A changed .env reaches running containers only when they are created again.
$envChanged = $made.Output -match 'created|updated'

if (-not $envExisted) {
    # A database volume from an earlier run was created with another password.
    $volumes = (Invoke-Capture docker @('volume', 'ls', '--quiet', '--filter', 'name=quiz-night_postgres-data')).Output
    if ($volumes -match 'quiz-night_postgres-data') {
        Write-Host 'Є база з попереднього запуску, створена з іншим паролем.' -ForegroundColor Yellow
        if (Confirm-Step 'Видалити стару локальну базу (усі локальні квізи зникнуть)?') {
            Invoke-Native docker @('compose', '--profile', 'web', 'down', '--volumes')
        } else {
            throw 'Залиш стару базу так: поверни старий .env або видали її пізніше (docker compose down --volumes).'
        }
    }
}

# ---------------------------------------------------------------- 3. ports
Write-Title 'Порти'
$postgresPort = [int](Get-EnvValue 'POSTGRES_PORT' '5432')
$postgresUser = Get-PortUser $postgresPort
if ($postgresUser) {
    Write-Host "  Порт $postgresPort зайнятий: $postgresUser." -ForegroundColor Yellow
    $container = ''
    if ($postgresUser -match '^Docker-контейнер (.+)$') { $container = $Matches[1] }
    if ($container -and (Confirm-Step "Зупинити контейнер $container (його дані лишаться; запустити знову: docker start $container)?")) {
        Invoke-Native docker @('stop', $container)
    } else {
        $free = 0
        foreach ($candidate in 5433..5440) { if (-not (Get-PortUser $candidate)) { $free = $candidate; break } }
        if ($free -and (Confirm-Step "Запустити базу Quiz Night на порту $free замість ${postgresPort}?")) {
            Invoke-Native $python[0] ($pyExtra + @((Join-Path $root 'scripts\make_env.py'), '--postgres-port', "$free"))
            $envChanged = $true
            $postgresPort = $free
        } else {
            throw "Порт $postgresPort зайнятий ($postgresUser). Звільни його або задай POSTGRES_PORT у .env (docs/QUICKSTART_WINDOWS.md, розділ 9)."
        }
    }
}
$busy = @()
foreach ($item in @(@{ Port = [int](Get-EnvValue 'REDIS_PORT' '6379'); Key = 'REDIS_PORT' }, @{ Port = 8000; Key = '' }, @{ Port = 5173; Key = '' })) {
    $user = Get-PortUser $item.Port
    if ($user) { $busy += "  порт $($item.Port): $user" }
}
if ($busy.Count -gt 0) {
    Write-Host ($busy -join [Environment]::NewLine) -ForegroundColor Yellow
    throw 'Звільни ці порти (зупини програму або контейнер) і запусти скрипт знову. Як знайти, хто тримає порт: docs/QUICKSTART_WINDOWS.md, розділ 9.'
}
Write-Host "  вільні (база на порту $postgresPort)"

# ---------------------------------------------------------------- 4-5. start
Write-Title 'Запуск (перший раз збирає образи й ставить залежності: 5-15 хвилин)'
$upArgs = @('compose', '--profile', 'web', 'up', '-d', '--build')
if ($envChanged) { $upArgs += '--force-recreate' }
Invoke-Native docker $upArgs
Wait-Url -Name 'API' -Url 'http://localhost:8000/ready' -Seconds 300
Wait-Url -Name 'Застосунок' -Url 'http://localhost:5173/' -Seconds 900
Invoke-Native docker @('compose', 'exec', '-T', 'api', 'python', 'manage.py', 'migrate', '--noinput')

# ---------------------------------------------------------------- 6. host + demo quiz
$seedNote = ''
if (-not $NoSeed) {
    Write-Title 'Ведуча і демо-квіз'
    $venvPython = Get-VenvPython $root
    if (-not (Test-Path $venvPython)) {
        Invoke-Native $python[0] ($pyExtra + @('-m', 'venv', (Join-Path $root '.venv')))
    }
    if ((Invoke-Capture $venvPython @('-c', 'import httpx')).Code -ne 0) {
        $pin = (Select-String -Path (Join-Path $root 'backend\requirements-dev.txt') -Pattern '^httpx==').Line
        Invoke-Native $venvPython @('-m', 'pip', 'install', '--quiet', $pin)
    }
    $email = Read-Host 'E-mail ведучої [demo@example.com]'
    if (-not $email) { $email = 'demo@example.com' }
    $name = Read-Host "Ім'я, яке бачать гравці [Ведуча]"
    if (-not $name) { $name = 'Ведуча' }
    $password = ''
    while ($true) {
        $password = Read-Secret 'Пароль ведучої (мінімум 8 символів, не лише цифри)'
        if ($password.Length -lt 8) { Write-Host 'Закороткий.' -ForegroundColor Yellow; continue }
        $again = Read-Secret 'Ще раз'
        if ($again -ceq $password) { break }
        Write-Host 'Не збігається, ще раз.' -ForegroundColor Yellow
    }
    $env:SEED_PASSWORD = $password
    try {
        $seed = Invoke-Capture $venvPython @((Join-Path $root 'scripts\seed.py'), '--api', 'http://localhost:8000', '--email', $email, '--name', $name)
    } finally {
        Remove-Item Env:SEED_PASSWORD -ErrorAction SilentlyContinue
        $password = $null
        $again = $null
    }
    Write-Host $seed.Output
    if ($seed.Code -ne 0) {
        $seedNote = "Ведучу не створено: якщо $email уже є, введи його старий пароль або запусти з -NoSeed."
    }
}

# ---------------------------------------------------------------- 7. addresses
Write-Title 'Адреси'
Write-Host '  Застосунок (ведуча)      http://localhost:5173/host'
Write-Host '  Команди                  http://localhost:5173/play'
Write-Host '  Адмінка Django           http://localhost:8000/admin/'
Write-Host '  API (Swagger)            http://localhost:8000/api/docs'
Write-Host '  Стан                     http://localhost:8000/health   http://localhost:8000/ready'
if ($LanIp) {
    Write-Host "  Ведуча для гри з телефонами (QR веде сюди)   http://${LanIp}:5173/host"
    Write-Host "  Команди з телефона в цій Wi-Fi              http://${LanIp}:5173/play"
    Write-Host '  Якщо телефон не відкриває: дозволь порт 5173 у брандмауері (docs/QUICKSTART_WINDOWS.md, розділ 7).'
}
Write-Host '  Логи: docker compose logs -f api      Зупинити: docker compose --profile web stop'
Write-Host ''
if ($seedNote) {
    Write-Host "⚠ Майже готово. $seedNote" -ForegroundColor Yellow
    exit 1
}
Write-Host '✅ Готово' -ForegroundColor Green
