#!/bin/sh
set -eu
exec dotnet Verdure.McpPlatform.Api.dll "$@"
