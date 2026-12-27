# Shared helpers for setup_local.ps1, verify_local.ps1 and predeploy.ps1 (dot-sourced).
# Works in Windows PowerShell 5.1 and PowerShell 7 (Windows, macOS, Linux).

$ErrorActionPreference = 'Stop'
# Python started from these scripts writes UTF-8 even into a pipe (Windows would use
# the ANSI code page, which has no Cyrillic).
$env:PYTHONUTF8 = '1'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 }
catch { Write-Verbose 'The console keeps its encoding (no console attached).' }

$script:OnWindows = ($PSVersionTable.PSEdition -eq 'Desktop') -or ($IsWindows -eq $true)

function Get-RepoRoot {
    return (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
}

function Get-VenvPython([string]$Root) {
    if ($script:OnWindows) { return Join-Path $Root '.venv\Scripts\python.exe' }
    return Join-Path $Root '.venv/bin/python'
}

function Get-SystemPython {
    # Python 3.12 for the venv: the "py" launcher on Windows, otherwise python3/python.
    if ($script:OnWindows -and (Get-Command py -ErrorAction SilentlyContinue)) {
        if ((Invoke-Capture py @('-3.12', '-c', 'import sys')).Code -eq 0) { return @('py', '-3.12') }
    }
    foreach ($name in @('python3.12', 'python3', 'python')) {
        if (Get-Command $name -ErrorAction SilentlyContinue) { return @($name) }
    }
    throw 'Python 3.12 не знайдено. Встанови його з python.org і запусти скрипт знову.'
}

function Test-Tool([string]$Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Invoke-Native {
    # Runs a program and throws if its exit code is not 0 (PowerShell does not by itself).
    param([Parameter(Mandatory)][string]$File, [string[]]$Arguments = @())
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$File завершився з кодом $LASTEXITCODE" }
}

function Invoke-Capture {
    # Runs a program and returns its output (stdout and stderr) and exit code, never throws.
    # Windows PowerShell 5.1 turns every stderr line of a redirected native command into a
    # terminating error when $ErrorActionPreference is Stop; here it is Continue.
    param([Parameter(Mandatory)][string]$File, [string[]]$Arguments = @())
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $lines = & $File @Arguments 2>&1 | ForEach-Object { "$_" }
        return [pscustomobject]@{ Output = ($lines -join [Environment]::NewLine); Code = $LASTEXITCODE }
    } finally { $ErrorActionPreference = $previous }
}

function Read-Secret([string]$Prompt) {
    # Hidden input. Read-Host input never goes to the PowerShell history (only command
    # lines do), and the value is returned to the caller, who puts it into an environment
    # variable of this process only and removes it afterwards.
    if ([Console]::IsInputRedirected) {
        # Piped input (automation, tests): nothing is echoed; -AsSecureString needs a console.
        Write-Host "${Prompt}: (з потоку вводу)"
        $line = [Console]::In.ReadLine()
        if ($null -eq $line) { return '' }
        return $line.Trim()
    }
    $secure = Read-Host -Prompt $Prompt -AsSecureString
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
}

function Write-Title([string]$Text) {
    Write-Host ''
    Write-Host "== $Text" -ForegroundColor Cyan
}
