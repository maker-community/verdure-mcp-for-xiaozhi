#!/usr/bin/env pwsh
param([string]$PublishDirectory = (Join-Path $PSScriptRoot '../artifacts/release'))
$ErrorActionPreference = 'Stop'
$assets = Join-Path $PublishDirectory 'wwwroot'
foreach ($item in 'hub.css','hub.css.br','hub.css.gz','brand/mark.svg') {
    if (!(Test-Path -LiteralPath (Join-Path $assets $item))) { throw "Missing published asset $item" }
}
if (Get-ChildItem -LiteralPath $assets -Recurse -File | Where-Object { $_.Name -match 'appsettings|\.wasm|index\.html' }) {
    throw 'Client config or stale WASM assets in publish directory'
}
$manifest = Get-Content -Raw -LiteralPath (Join-Path $PublishDirectory 'Verdure.McpPlatform.Api.staticwebassets.endpoints.json') | ConvertFrom-Json
if (!($manifest.Endpoints.Route -match '^hub\.[a-z0-9]+\.css$')) { throw 'Missing fingerprinted stylesheet' }
Write-Output 'Static SSR compression and asset checks passed'
