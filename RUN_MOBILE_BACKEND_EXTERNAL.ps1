param(
    [string]$HostAddress = "127.0.0.1",
    [int]$Port = 8000
)

Write-Host "Starting HR Mobile Backend for hardened deployment..."
Write-Host "Host: $HostAddress  Port: $Port"
Write-Host "Use reverse proxy / tunnel with HTTPS for external access."

py -m uvicorn mobile_backend.main:app --host $HostAddress --port $Port
