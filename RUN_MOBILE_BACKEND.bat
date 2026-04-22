@echo off
setlocal
if not defined HR_MOBILE_ADMIN_TOKEN set HR_MOBILE_ADMIN_TOKEN=change-me-admin-token
py -m uvicorn mobile_backend.main:app --host 0.0.0.0 --port 8000
endlocal
