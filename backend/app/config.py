"""Application configuration for OmniMedia Studio v2.0."""
from __future__ import annotations

import base64
import hashlib
import os
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OMNI_",
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000
    public_base_url: str = "http://127.0.0.1:8000"

    # Database
    database_url: str = f"sqlite+aiosqlite:///{(BASE_DIR / 'data' / 'omni_studio.db').as_posix()}"

    # Security & Encryption
    secret_key: str = ""
    master_encryption_key: str = ""
    dev_auto_login: bool = True
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7
    bootstrap_admin_username: str = "admin"
    bootstrap_admin_password: str = "omni-admin-v2"

    # Storage
    storage_backend: str = "local"  # local | s3
    local_storage_dir: str = str(BASE_DIR / "data" / "media")
    signed_url_ttl_seconds: int = 3600
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"

    # AI Model Gateway
    llm_provider: str = "openai_compat"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_fast_model: str = "gpt-4o-mini"
    llm_strong_model: str = "gpt-4o"
    vlm_model: str = "gpt-4o"
    embedding_model: str = "text-embedding-3-small"

    # Runtime & Concurrency
    dag_max_concurrency: int = 6
    cdp_pool_size: int = 2
    enable_scheduler: bool = True
    quality_threshold: int = 85

    def resolved_secret_key(self) -> str:
        if self.secret_key:
            return self.secret_key
        key_file = BASE_DIR / "data" / ".secret_key"
        key_file.parent.mkdir(parents=True, exist_ok=True)
        if key_file.exists():
            return key_file.read_text(encoding="utf-8").strip()
        generated = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
        key_file.write_text(generated, encoding="utf-8")
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
        return generated

    def resolved_aes_key(self) -> bytes:
        raw = self.master_encryption_key or self.resolved_secret_key()
        return hashlib.sha256(raw.encode("utf-8")).digest()

    @property
    def is_production(self) -> bool:
        return self.env.lower() in {"prod", "production"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    Path(settings.local_storage_dir).mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)
    return settings
