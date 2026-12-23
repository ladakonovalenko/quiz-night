# PSScriptAnalyzer settings for scripts/*.ps1 (run in CI by ops.yml).
@{
    IncludeDefaultRules = $true
    # Interactive console scripts: Write-Host is how they talk to the person.
    ExcludeRules = @('PSAvoidUsingWriteHost')
    Rules = @{
        # Windows PowerShell 5.1 is the default on Windows; PowerShell 7 runs them too.
        PSUseCompatibleSyntax = @{ Enable = $true; TargetVersions = @('5.1', '7.4') }
        PSUseCompatibleCmdlets = @{ Compatibility = @('desktop-5.1.14393.206-windows') }
    }
}
