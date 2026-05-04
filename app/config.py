from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    database_url: str = "sqlite:///./data/emailagent.db"

    # Gmail OAuth
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_redirect_uri: str = "http://localhost:8000/auth/callback"

    # Anthropic
    anthropic_api_key: str = ""

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"

    # ntfy
    ntfy_base_url: str = ""
    ntfy_topic: str = "email-agent"
    notifications_enabled: bool = False

    # App
    secret_key: str = "change-me"
    debug: bool = False

    model_config = {"env_file": ".env"}


settings = Settings()
