"""
Enterprise Video KYC Platform - Centralized Configuration Management
Powered by Pydantic v2 Settings.
Validates environment variables, API keys, and cloud configurations.
"""

from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application Settings schema.
    Loads configurations from environment variables or a local .env file.
    Default values allow zero-config local development with mock fallbacks.
    """
    
    # Core Application Settings
    APP_NAME: str = "Enterprise Video KYC Engine"
    APP_ENV: str = "development"  # Options: 'development', 'staging', 'production'
    DEBUG: bool = True
    PORT: int = 8000
    HOST: str = "0.0.0.0"

    # Multimodal AI (Google Gemini via AI Studio - 100% Free Tier)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # AWS Cloud Infrastructure Settings
    # Region defaults to 'ap-south-1' (Mumbai), the standard region for Indian Banking/RBI compliance
    AWS_REGION: str = "ap-south-1"
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    S3_BUCKET_NAME: str = "video-kyc-vault-dev"
    DYNAMODB_TABLE_NAME: str = "video-kyc-sessions"

    # Cloud Fallback Control:
    # When USE_MOCK_AWS is True, the application uses local disk storage and
    # in-memory state tracking. This ensures the entire system runs locally
    # even before AWS credentials or cards are configured!
    USE_MOCK_AWS: bool = True

    # Biometric & Fraud Verification Thresholds
    # Face match score ranges from 0.0 to 100.0 (Cosine similarity percentage)
    SIMILARITY_THRESHOLD: float = 75.0
    # Jaro-Winkler string similarity percentage for name cross-validation
    FUZZY_NAME_THRESHOLD: float = 80.0

    # Pydantic v2 Configuration
    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore"  # Ignore any extra environment variables without throwing errors
    )


@lru_cache()
def get_settings() -> Settings:
    """
    Singleton factory function that creates and caches the Settings instance.
    Using @lru_cache ensures the .env file is read from disk only once,
    maximizing performance across high-frequency API calls.
    """
    return Settings()
