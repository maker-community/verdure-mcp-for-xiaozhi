#!/usr/bin/env pwsh
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$compose = Join-Path $root 'docker/docker-compose.single-image.yml'
if ((Get-Content -LiteralPath $compose -Raw) -match 'wwwroot/appsettings') { throw 'Unexpected client config mount' }
docker compose -f $compose config -q
if ($LASTEXITCODE) { throw 'Compose validation failed' }
& (Join-Path $PSScriptRoot 'test-config-compression.ps1')
python -X utf8 (Join-Path $root 'tests/image_smoke.py')
if ($LASTEXITCODE) { throw 'Build verdure-hub:ssr-check and check the image smoke results' }
