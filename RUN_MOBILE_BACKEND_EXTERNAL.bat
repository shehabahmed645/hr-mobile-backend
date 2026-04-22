@echo off
echo Starting HR Mobile Backend for hardened deployment...
echo Use reverse proxy / tunnel with HTTPS for external access.
py -m uvicorn mobile_backend.main:app --host 127.0.0.1 --port 8000
pause
