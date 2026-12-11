from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    MODEL_PROVIDER: str = "ollama"
    MODEL_NAME: str = "qwen2.5-coder:1.5b-instruct"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    MODEL_TEMPERATURE: float = 0.1
    MODEL_CONTEXT_SIZE: int = 8192

    GITHUB_TOKEN: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = Settings()
