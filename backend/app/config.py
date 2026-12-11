"""Central settings, read from environment variables (prefix SC_) or a .env file."""
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="SC_", extra="ignore")

    debug: bool = True
    # Hosted providers usually expose DATABASE_URL, so accept both spellings.
    database_url: str = Field(
        "sqlite:///./socialsponge.db",
        validation_alias=AliasChoices("SC_DATABASE_URL", "DATABASE_URL"),
    )
    secret_key: str = "dev-only-secret-change-me-dev-only-secret"
    access_token_minutes: int = 30
    refresh_token_days: int = 30
    reset_code_minutes: int = 15
    bcrypt_rounds: int = 12

    # Moderation: new events from non-admins wait for admin approval.
    require_event_approval: bool = False
    # Comma separated list, empty = anyone can sign up.
    allowed_email_domains: str = ""
    auto_seed: bool = True

    service_fee_cents: int = 99  # added to paid tickets only
    cors_origins: str = "*"

    @property
    def email_domains(self) -> list[str]:
        return [d.strip().lower() for d in self.allowed_email_domains.split(",") if d.strip()]


settings = Settings()

if not settings.debug and settings.secret_key.startswith("dev-only"):
    raise RuntimeError("Set SC_SECRET_KEY to a strong random value when SC_DEBUG is false.")
