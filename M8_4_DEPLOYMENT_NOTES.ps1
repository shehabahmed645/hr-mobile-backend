$envFile = Join-Path $PSScriptRoot ".env.mobile_backend.example"
Write-Host "Use the values in .env.mobile_backend.example as a template."
Write-Host "For HTTPS production deployment, run this backend behind a reverse proxy / tunnel with TLS."
