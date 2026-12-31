#!/usr/bin/env pwsh
param([switch]$SkipBuild, [switch]$ApiOnly, [switch]$TestData)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if (!$SkipBuild) {
        dotnet publish src/Verdure.McpPlatform.Api -c Release --no-restore -o artifacts/release
        if ($LASTEXITCODE) { throw 'Release publish failed' }
    }
    & (Join-Path $PSScriptRoot 'test-config-compression.ps1')
    if (!$ApiOnly) {
        # All data is generated inside tests/website.py, even with -TestData.
        python -X utf8 tests/website.py
        if ($LASTEXITCODE) { throw 'Website regression failed' }
    }
} finally { Pop-Location }
