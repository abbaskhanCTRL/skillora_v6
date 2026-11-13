import os
import secrets
from pathlib import Path
from typing import List, Optional
from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=os.path.join(BACKEND_DIR, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # General metadata
    PROJECT_NAME: str = "Skillora AI Multi-Agent Career Intelligence"
    APP_NAME: str = "Skillora"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = Field(
        default="development",
        validation_alias=AliasChoices("ENVIRONMENT", "APP_ENV"),
    )
    DEBUG: bool = False
    API_V1_STR: str = "/api/v1"
    BACKEND_DIR: str = str(BACKEND_DIR)

    # Server binding
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # Security & Auth (loaded from env / Vault in prod; ephemeral random in local dev if unset)
    SECRET_KEY: str = ""
    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    PII_ENCRYPTION_KEY: str = ""
    BLIND_INDEX_KEY: str = ""
    API_KEY_SALT: str = ""

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    # Database: Native PostgreSQL with psycopg v3, pgcrypto, pg_trgm, RLS
    DATABASE_URL: str = Field(
        default="postgresql+psycopg://skillora_app:CHANGE_ME@127.0.0.1:5433/skillora_v5"
    )
    ALEMBIC_DATABASE_URL: Optional[str] = None
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_CONNECT_TIMEOUT: int = 5
    DB_STATEMENT_TIMEOUT_MS: int = 10000
    AUTO_CREATE_TABLES: bool = False

    # Opt-in synthetic demo seeding (disabled by default; never create admins in normal mode)
    SEED_DEMO_DATA: bool = False
    SEED_DEMO_ADMIN: bool = False

    # Redis (optional; core API operates in-process without requiring Redis)
    REDIS_URL: Optional[str] = None

    # Scoring Constants (Loaded from spec/constants.yaml under Rule R2)
    SCORING_VERSION: str = "1.0"
    WEIGHT_SKILL: float = 0.35
    WEIGHT_CRITICAL: float = 0.30
    WEIGHT_SEMANTIC: float = 0.15
    WEIGHT_EXP: float = 0.10
    WEIGHT_MARKET: float = 0.10

    ALPHA_PROFICIENCY: float = 0.40
    BETA_SEMANTIC: float = 0.50
    DEFAULT_EXPECTED_LEVEL: float = 0.70

    # Gap Thresholds
    GAP_THRESHOLD_MATCHED: float = 0.90
    GAP_THRESHOLD_PARTIAL: float = 0.30
    GAP_THRESHOLD_CRITICAL_SIZE: float = 0.40

    # Priority Weights: 0.40*criticality + 0.25*market + 0.20*centrality + 0.15*gap_size
    PRIORITY_WEIGHT_CRITICALITY: float = 0.40
    PRIORITY_WEIGHT_MARKET: float = 0.25
    PRIORITY_WEIGHT_CENTRALITY: float = 0.20
    PRIORITY_WEIGHT_GAP_SIZE: float = 0.15

    # Legal Disclaimer
    DISCLAIMER_TEXT: str = (
        "This score is a job-specific compatibility indicator, not a hiring "
        "probability or a guarantee of employment."
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Rule R2 Spec-Lock: enforce consistency with spec/constants.yaml
        spec_path = os.path.join(BACKEND_DIR, "spec", "constants.yaml")
        if os.path.exists(spec_path):
            try:
                import yaml
                with open(spec_path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                sc = data.get("scoring", {})
                if "WEIGHT_SKILL" in sc:
                    self.WEIGHT_SKILL = float(sc["WEIGHT_SKILL"])
                    self.WEIGHT_CRITICAL = float(sc["WEIGHT_CRITICAL"])
                    self.WEIGHT_SEMANTIC = float(sc["WEIGHT_SEMANTIC"])
                    self.WEIGHT_EXP = float(sc["WEIGHT_EXP"])
                    self.WEIGHT_MARKET = float(sc["WEIGHT_MARKET"])
                    self.ALPHA_PROFICIENCY = float(sc["ALPHA_PROFICIENCY"])
                    self.SCORING_VERSION = str(sc["SCORING_VERSION"])
            except Exception as e:
                import logging
                logging.getLogger("config").warning("Could not read spec/constants.yaml: %s", e)

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_postgres_only(cls, v: str) -> str:
        lower = (v or "").strip().lower()
        if lower.startswith("sqlite") or not lower.startswith("postgresql"):  # prohibit SQLite
            raise ValueError("Only PostgreSQL DATABASE_URL is permitted; SQLite fallback is prohibited.")
        return v

    @field_validator("WEIGHT_MARKET")
    @classmethod
    def validate_weights_sum(cls, v: float, info) -> float:
        w_skill = info.data.get("WEIGHT_SKILL", 0.35)
        w_crit = info.data.get("WEIGHT_CRITICAL", 0.30)
        w_sem = info.data.get("WEIGHT_SEMANTIC", 0.15)
        w_exp = info.data.get("WEIGHT_EXP", 0.10)
        total = round(w_skill + w_crit + w_sem + w_exp + v, 6)
        if total != 1.0:
            raise ValueError(f"Scoring weights must sum to 1.0, got {total}")
        return v

    @model_validator(mode="after")
    def validate_and_initialize_secrets(self) -> "Settings":
        secret_fields = (
            "SECRET_KEY",
            "JWT_SECRET",
            "PII_ENCRYPTION_KEY",
            "BLIND_INDEX_KEY",
            "API_KEY_SALT",
        )
        is_prod = (self.ENVIRONMENT or "").strip().lower() in ("production", "staging")
        if is_prod:
            missing = []
            for field in secret_fields:
                val = (getattr(self, field, "") or "").strip()
                lower_val = val.lower()
                if not val or len(val) < 16 or "change_me" in lower_val or "placeholder" in lower_val:
                    missing.append(field)
            db_lower = (self.DATABASE_URL or "").lower()
            if "change_me" in db_lower or "placeholder" in db_lower:
                missing.append("DATABASE_URL")
            if missing:
                raise ValueError(
                    f"Missing or placeholder production configuration values: {', '.join(missing)}"
                )
        else:
            for field in secret_fields:
                if not (getattr(self, field, "") or "").strip():
                    setattr(self, field, secrets.token_urlsafe(32))
        return self

settings = Settings()

# Ensure directories exist
os.makedirs(os.path.join(BACKEND_DIR, "data", "samples"), exist_ok=True)
os.makedirs(os.path.join(BACKEND_DIR, "data", "taxonomy"), exist_ok=True)
os.makedirs(os.path.join(BACKEND_DIR, "uploads"), exist_ok=True)
os.makedirs(os.path.join(BACKEND_DIR, "reports"), exist_ok=True)

