<#
.SYNOPSIS
  Розгортає репозиторій із bundle-файлу і ставить усе потрібне для роботи.

.DESCRIPTION
  1. Перевіряє bundle: читається (list-heads), після клону — git bundle verify.
  2. Наявну папку з такою назвою НЕ видаляє, а перейменовує на <назва>-old-<дата>.
  3. Клонує bundle, робить локальними всі гілки, теги приходять разом із клоном.
  4. Звіряє хеш main з очікуваним (параметр -ExpectedMain або файл MAIN_HASH.txt поруч із bundle).
  5. Ставить origin на GitHub (нічого не пушить).
  6. Створює .venv, ставить залежності бекенду, npm ci, браузер для Playwright, pre-commit.
  7. Створює .env з новими секретами (scripts/make_env.py) або доповнює наявний.

.EXAMPLE
  .\scripts\setup_local.ps1 -Bundle $HOME\Downloads\quiz-night.bundle -Target C:\dev\quiz-night
#>
param(
    [string]$Bundle = (Join-Path (Join-Path $HOME 'Downloads') 'quiz-night.bundle'),
    [string]$Target = (Join-Path (Get-Location) 'quiz-night'),
    [string]$ExpectedMain = '',
    [string]$Remote = 'https://github.com/ladakonovalenko/quiz-night.git',
    [switch]$SkipInstall
)

. (Join-Path $PSScriptRoot '_common.ps1')

Write-Title 'Інструменти'
foreach ($tool in @('git', 'node', 'npm')) {
    if (-not (Test-Tool $tool)) { throw "Не знайдено $tool. Встанови його і запусти скрипт знову." }
}
$python = @(Get-SystemPython)   # @(): a one-item array would come back as a string
Write-Host "git, node, npm, python ($($python -join ' ')) — є"
if (-not (Test-Tool 'docker')) {
    Write-Host 'Docker не знайдено: setup пройде, але verify_local.ps1 і predeploy.ps1 його потребують.' -ForegroundColor Yellow
}

Write-Title 'Bundle'
$Bundle = (Resolve-Path $Bundle).Path
$heads = Invoke-Capture git @('bundle', 'list-heads', $Bundle)
if ($heads.Code -ne 0 -or $heads.Output -notmatch 'refs/heads/main') {
    throw "Це не bundle репозиторію або він пошкоджений: $Bundle"
}
Write-Host "Bundle читається: $Bundle"
if (-not $ExpectedMain) {
    $hashFile = Join-Path (Split-Path $Bundle) 'MAIN_HASH.txt'
    if (Test-Path $hashFile) { $ExpectedMain = (Get-Content $hashFile -Raw).Trim() }
}

Write-Title 'Клон'
if (Test-Path $Target) {
    $old = "$Target-old-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Move-Item $Target $old
    Write-Host "Стару папку відкладено (не видалено): $old" -ForegroundColor Yellow
}
Invoke-Native git @('clone', '--quiet', $Bundle, $Target)
Set-Location $Target
Invoke-Native git @('bundle', 'verify', '--quiet', $Bundle)
Write-Host 'git bundle verify: файл цілий'

$local = @(git for-each-ref --format='%(refname:strip=2)' refs/heads)
$branches = @(git for-each-ref --format='%(refname:strip=3)' refs/remotes/origin |
    Where-Object { $_ -and $_ -ne 'HEAD' })
foreach ($name in $branches) {
    if ($local -notcontains $name) { Invoke-Native git @('branch', '--quiet', $name, "origin/$name") }
}
Invoke-Native git @('checkout', '--quiet', 'main')
Write-Host "Гілок: $($branches.Count), тегів: $(@(git tag).Count), поточна: main"

$main = (git rev-parse main).Trim()
if ($ExpectedMain) {
    if ($main -ne $ExpectedMain) { throw "main = $main, а очікувався $ExpectedMain. Bundle не той." }
    Write-Host "main = $main — збігається з очікуваним" -ForegroundColor Green
} else {
    Write-Host "main = $main (очікуваний хеш не задано: -ExpectedMain або MAIN_HASH.txt)" -ForegroundColor Yellow
}
Invoke-Native git @('remote', 'set-url', 'origin', $Remote)
Write-Host "origin -> $Remote (нічого не запушено)"

# .env з новими секретами (scripts/make_env.py; наявний .env лише доповнює, не друкує секретів).
$pyArgs = @()
if ($python.Count -gt 1) { $pyArgs = $python[1..($python.Count - 1)] }
Invoke-Native $python[0] ($pyArgs + @('scripts/make_env.py'))

if ($SkipInstall) { Write-Host 'Встановлення пропущено (-SkipInstall).'; return }

Write-Title 'Бекенд: .venv і залежності'
$extra = @()
if ($python.Count -gt 1) { $extra = $python[1..($python.Count - 1)] }
Invoke-Native $python[0] ($extra + @('-m', 'venv', '.venv'))
$venv = Get-VenvPython (Get-Location).Path
Invoke-Native $venv @('-m', 'pip', 'install', '--quiet', '--upgrade', 'pip')
Invoke-Native $venv @('-m', 'pip', 'install', '--quiet', '-r', 'backend/requirements-dev.txt')

Write-Title 'Фронтенд: npm ci і браузер для Playwright'
Push-Location frontend
try {
    Invoke-Native npm @('ci', '--no-audit', '--no-fund')
    Invoke-Native npx @('playwright', 'install', 'chromium')
} finally { Pop-Location }

Write-Title 'pre-commit'
Invoke-Native $venv @('-m', 'pre_commit', 'install')

Write-Host ''
Write-Host "Готово. Далі: Set-Location $Target; .\scripts\verify_local.ps1" -ForegroundColor Green
