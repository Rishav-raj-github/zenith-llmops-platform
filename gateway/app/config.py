import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    """
    Standardizes Gateway runtime configurations.
    Pulls variables from Environment or local .env with fallback defaults.
    """
    PORT: int = 8000
    HOST: str = "0.0.0.0"
    DEBUG: bool = True

    # External Model Provider Credentials
    GEMINI_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""

    # Caching and Routing Gateway Profiles
    CACHE_THRESHOLD: float = 0.85
    ROUTE_PROFILE: str = "cost-effective" # Options: cost-effective, high-quality, local-only

    # Local Observability Databases
    DB_PATH: str = "llmops_gateway.db"
    
    # System Prompts Registry
    SYSTEM_PROMPT: str = (
        "You are Zenith AI, a production-grade helpful assistant deployed inside "
        "the Zenith LLMOps ecosystem. Answer questions with structured clarity."
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"

# Single instantiated global settings configuration object
settings = Settings()
