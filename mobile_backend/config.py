import os
from dataclasses import dataclass, asdict

def _to_bool(v, default=False):
    if v is None:
        return default
    return str(v).strip().lower() in {"1", "true", "yes", "on"}

@dataclass
class BackendSettings:
    app_name: str = os.getenv("MOBILE_BACKEND_APP_NAME", "HR Mobile Backend")
    host: str = os.getenv("MOBILE_BACKEND_HOST", "0.0.0.0")
    port: int = int(os.getenv("MOBILE_BACKEND_PORT", "8000"))
    base_path: str = os.getenv("MOBILE_BACKEND_BASE_PATH", "")
    cors_origins: str = os.getenv("MOBILE_BACKEND_CORS_ORIGINS", "*")
    ssl_verify: bool = _to_bool(os.getenv("MOBILE_BACKEND_SSL_VERIFY", "true"), True)
    trusted_hosts: str = os.getenv("MOBILE_BACKEND_TRUSTED_HOSTS", "127.0.0.1,localhost")
    public_base_url: str = os.getenv("MOBILE_BACKEND_PUBLIC_BASE_URL", "http://127.0.0.1:8000")
    max_request_bytes: int = int(os.getenv("MOBILE_BACKEND_MAX_REQUEST_BYTES", str(2 * 1024 * 1024)))
    secure_headers_enabled: bool = _to_bool(os.getenv("MOBILE_BACKEND_SECURE_HEADERS", "true"), True)
    rate_limit_window_seconds: int = int(os.getenv("MOBILE_BACKEND_RATE_LIMIT_WINDOW_SECONDS", "60"))
    rate_limit_requests_per_window: int = int(os.getenv("MOBILE_BACKEND_RATE_LIMIT_REQUESTS_PER_WINDOW", "60"))
    login_lock_window_minutes: int = int(os.getenv("MOBILE_BACKEND_LOGIN_LOCK_WINDOW_MINUTES", "15"))
    login_max_failures: int = int(os.getenv("MOBILE_BACKEND_LOGIN_MAX_FAILURES", "5"))
    deployment_mode: str = os.getenv("MOBILE_BACKEND_MODE", "development")
    ip_whitelist: str = os.getenv("MOBILE_BACKEND_IP_WHITELIST", "")
    suspicious_request_threshold: int = int(os.getenv("MOBILE_BACKEND_SUSPICIOUS_REQUEST_THRESHOLD", "20"))
    force_device_session_binding: bool = _to_bool(os.getenv("MOBILE_BACKEND_FORCE_DEVICE_SESSION_BINDING", "true"), True)
    admin_api_key: str = os.getenv("MOBILE_BACKEND_ADMIN_API_KEY", "")
    enable_docs: bool = _to_bool(os.getenv("MOBILE_BACKEND_ENABLE_DOCS", "true"), True)

    def cors_list(self):
        raw = str(self.cors_origins or "*").strip()
        if raw == "*":
            return ["*"]
        return [x.strip() for x in raw.split(",") if x.strip()]

    def trusted_hosts_list(self):
        return [x.strip() for x in str(self.trusted_hosts or "").split(",") if x.strip()]

    def public_dict(self):
        d = asdict(self)
        d["cors_origins"] = self.cors_list()
        d["trusted_hosts"] = self.trusted_hosts_list()
        return d

settings = BackendSettings()


def ip_whitelist_list(self):
    return [x.strip() for x in str(self.ip_whitelist or "").split(",") if x.strip()]
