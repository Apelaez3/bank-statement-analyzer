from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BANK_ANALYZER_",
        env_file=".env",
        extra="ignore",
    )

    environment: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"
    reload: bool = False
    database_url: str = "sqlite:///./data/bank_analyzer.db"
    upload_dir: Path = Path("./uploads")
    max_upload_bytes: int = 10 * 1024 * 1024
    recommendation_high_category_percent: int = 50
    recommendation_spending_increase_percent: int = 25
    recommendation_high_bank_fee_percent: int = 2
    recommendation_high_bank_fee_amount: int = 50000
    recommendation_cash_withdrawal_count: int = 4
    recommendation_debt_ratio_percent: int = 30
    recommendation_uncategorized_percent: int = 20
    recommendation_unusual_merchant_percent: int = 40
    recommendation_low_quality_percent: int = 20
    ai_enabled: bool = True
    ai_provider: str = "openai"
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.0-flash"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    ai_prompt_version: str = "ai-mvp-v1"
    ai_max_output_tokens: int = 1200


@lru_cache
def get_settings() -> Settings:
    return Settings()
