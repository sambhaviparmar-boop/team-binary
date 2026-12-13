# Dot-source this file to load the private research connection settings into this shell.
$researchEnvironment = Join-Path $PSScriptRoot '..\..\.env.research'
foreach ($line in Get-Content -LiteralPath $researchEnvironment) {
    if ($line -match '^(FREIGHTIQ_[A-Z0-9_]+)="(.*)"$') {
        [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], 'Process')
    }
}
