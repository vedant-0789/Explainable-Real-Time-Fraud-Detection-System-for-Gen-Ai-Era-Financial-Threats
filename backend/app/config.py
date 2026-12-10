"""Settings. Secrets come from the environment; nothing sensitive is defaulted
to a usable value in production (see `validate_production`)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AEGISX_", extra="ignore")

    env: str = "development"
    database_url: str = f"sqlite:///{(ROOT / 'backend' / 'aegisx.db').as_posix()}"
    jwt_secret: str = "dev-only-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 8
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    rate_limit_per_minute: int = 120
    login_rate_limit_per_minute: int = 10
    seed_demo_data: bool = True
    results_dir: str = str(ROOT / "results")
    models_dir: str = str(ROOT / "models")

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def validate_production(self) -> list[str]:
        """Returned by /health so a misconfigured deployment is visible, not silent."""
        problems = []
        if self.env != "development":
            if "insecure" in self.jwt_secret or len(self.jwt_secret) < 32:
                problems.append("AEGISX_JWT_SECRET is weak or default")
            if "*" in self.cors_origins:
                problems.append("CORS is wide open")
            if self.database_url.startswith("sqlite"):
                problems.append("running on SQLite outside development")
        return problems


@lru_cache
def settings() -> Settings:
    return Settings()
