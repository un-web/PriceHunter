"""Load and validate local application settings without exposing input values."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic_settings.exceptions import SettingsError as SourceSettingsError


class SettingsError(ValueError):
    """Configuration failure with safe field names and messages."""

    def __init__(self, issues: tuple[tuple[str, str], ...]) -> None:
        self.issues = issues
        super().__init__("; ".join(f"{field}: {message}" for field, message in issues))


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PRICEHUNTER_",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    data_dir: Path = Path("data")
    database_url: str = Field(
        default_factory=lambda data: (
            f"sqlite:///{(data['data_dir'] / 'pricehunter.sqlite3').as_posix()}"
        ),
        repr=False,
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: SecretStr | None = None
    smtp_host: str | None = Field(default=None, repr=False)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: SecretStr | None = None
    smtp_password: SecretStr | None = None
    email_from: SecretStr | None = None
    email_to: SecretStr | None = None

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        prefix = "sqlite:///"
        path = value.removeprefix(prefix)
        if (
            not value.startswith(prefix)
            or not path.strip("/")
            or path.endswith("/")
            or path.startswith("//")
            or path in (".", "..", ":memory:")
            or Path(path).suffix not in (".db", ".sqlite", ".sqlite3")
            or any(char in value for char in "?#\x00\n\r")
        ):
            raise ValueError(
                "use sqlite:/// followed by a local .db, .sqlite or .sqlite3 file"
            )
        return value


def load_settings(*, env_file: Path | None = None) -> AppSettings:
    """Load defaults, the optional dotenv file, and process environment overrides."""
    if env_file is not None and not env_file.is_file():
        raise SettingsError((("env_file", "choose an existing local dotenv file"),))

    try:
        return AppSettings(_env_file=env_file, _env_file_encoding="utf-8")
    except ValidationError as error:
        issues = tuple(
            (f"PRICEHUNTER_{item['loc'][0].upper()}", item["msg"])
            for item in error.errors(include_input=False, include_context=False)
            if item["type"] != "default_factory_not_called"
        )
    except (OSError, UnicodeError, SourceSettingsError):
        issues = (("env_file", "check read permissions and UTF-8 encoding"),)

    raise SettingsError(issues)
