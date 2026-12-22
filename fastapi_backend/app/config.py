import os
from dotenv import load_dotenv

load_dotenv()

_DEV_FALLBACK_SECRET = "srms-local-dev-jwt-key-do-not-use-in-production"


def validate_runtime_config(app_env: str, raw_secret: str) -> str:
    """
    Fail-fast in production if SECRET_KEY is missing, too short, or still the dev default.
    """
    env_clean = (app_env or "development").strip().lower()
    secret_clean = (raw_secret or "").strip()
    if env_clean == "production":
        if not secret_clean or secret_clean == _DEV_FALLBACK_SECRET or len(secret_clean) < 32:
            raise RuntimeError(
                "FATAL: SECRET_KEY must be explicitly configured (>= 32 chars, non-default) when APP_ENV=production."
            )
        return secret_clean
    return secret_clean or _DEV_FALLBACK_SECRET


class Settings:
    PROJECT_NAME: str = "SRMS API"
    APP_ENV: str = os.getenv("APP_ENV", "development").lower()  # development | production
    SECRET_KEY: str = validate_runtime_config(
        os.getenv("APP_ENV", "development"),
        os.getenv("SECRET_KEY", ""),
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", str(60 * 12)))  # 12 hours

    # Strict CORS origins (comma-separated in production, e.g. https://srms.vercel.app)
    ALLOWED_ORIGINS_RAW: str = os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    # Reverse-proxy trust configuration for accurate client IP extraction
    # Set TRUSTED_PROXY_HOPS=1 behind a single reverse proxy (e.g. Render / Nginx / Cloudflare)
    TRUSTED_PROXY_HOPS: int = int(os.getenv("TRUSTED_PROXY_HOPS", "0"))
    TRUSTED_PROXIES_RAW: str = os.getenv("TRUSTED_PROXIES", "")

    MAX_UPLOAD_BYTES: int = int(os.getenv("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024)))  # 5 MB max Excel/CSV
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "").strip()

    DB_HOST: str = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT: int = int(os.getenv("DB_PORT", "3306"))
    DB_DATABASE: str = os.getenv("DB_DATABASE", "srms")
    DB_USERNAME: str = os.getenv("DB_USERNAME", "root")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")
    DB_SSL: bool = os.getenv("DB_SSL", "false").lower() in ("true", "1", "yes")

    @property
    def ALLOWED_ORIGINS(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS_RAW.split(",") if o.strip()]

    @property
    def TRUSTED_PROXIES(self) -> set[str]:
        return {p.strip() for p in self.TRUSTED_PROXIES_RAW.split(",") if p.strip()}

    @property
    def IS_PRODUCTION(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def DATABASE_URL(self) -> str:
        override = os.getenv("DATABASE_URL", "").strip()
        if override:
            return override
        pwd = f":{self.DB_PASSWORD}" if self.DB_PASSWORD else ""
        return f"mysql+pymysql://{self.DB_USERNAME}{pwd}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_DATABASE}?charset=utf8mb4"


settings = Settings()
