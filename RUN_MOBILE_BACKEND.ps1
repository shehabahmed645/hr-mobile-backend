if (-not $env:HR_MOBILE_ADMIN_TOKEN) { $env:HR_MOBILE_ADMIN_TOKEN = "change-me-admin-token" }
py -m uvicorn mobile_backend.main:app --host 0.0.0.0 --port 8000
