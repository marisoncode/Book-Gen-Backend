from pathlib import Path
from typing import List     
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "AI Educational Book Studio"
    APP_VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api/v1"
    STORAGE_ROOT: str = "../storage"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    MAX_UPLOAD_SIZE_MB: int = 25

    # AI Provider Keys (optional)
    GEMINI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    GROQ_API_KEY_2: str = ""

    # Azure OpenAI Fallback
    AZURE_OPENAI_ENDPOINT: str = ""
    AZURE_OPENAI_API_KEY: str = ""
    AZURE_OPENAI_MODEL: str = "gpt-4.1-mini"

    # Cloudflare Workers AI (Primary + Failover Account)
    CLOUDFLARE_API_TOKEN: str = ""
    CLOUDFLARE_ACCOUNT_ID: str = ""
    CLOUDFLARE_API_TOKEN_2: str = ""
    CLOUDFLARE_ACCOUNT_ID_2: str = ""

    REPLICATE_API_TOKEN: str = ""

    # Default models
    DEFAULT_GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    DEFAULT_GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_FALLBACK_MODEL: str = "qwen/qwen3.8-27b"
    DEFAULT_CLOUDFLARE_IMAGE_MODEL: str = "@cf/black-forest-labs/flux-1-schnell"

    # Adobe Illustrator & InDesign local bridges
    ILLUSTRATOR_BRIDGE_URL: str = "http://127.0.0.1:8765"
    ILLUSTRATOR_BRIDGE_TOKEN: str = "local-dev-bridge-token"
    INDESIGN_BRIDGE_URL: str = "http://127.0.0.1:8766"
    INDESIGN_BRIDGE_TOKEN: str = "local-dev-bridge-token"

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def storage_path(self) -> Path:
        base = Path(__file__).resolve().parents[2]
        p = Path(self.STORAGE_ROOT)
        if not p.is_absolute():
            p = (base / p).resolve()
        return p

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
