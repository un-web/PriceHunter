import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.settings import SettingsError, load_settings


@pytest.fixture(autouse=True)
def clean_settings_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in os.environ:
        if key.upper().startswith("PRICEHUNTER_"):
            monkeypatch.delenv(key)


def test_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("PRICEHUNTER_LOG_LEVEL=DEBUG\n", encoding="utf-8")

    settings = load_settings()

    assert settings.data_dir == Path("data")
    assert settings.database_url == "sqlite:///data/pricehunter.sqlite3"
    assert settings.log_level == "INFO"
    assert settings.telegram_bot_token is None
    assert settings.smtp_password is None
    assert settings.email_to is None
    assert not settings.data_dir.exists()


def test_environment_overrides_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / "settings.env"
    env_file.write_text(
        "PRICEHUNTER_LOG_LEVEL=WARNING\nPRICEHUNTER_DATA_DIR=local-data\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PRICEHUNTER_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("PRICEHUNTER_DATA_DIR", "")

    settings = load_settings(env_file=env_file)

    assert settings.log_level == "DEBUG"
    assert settings.database_url == "sqlite:///local-data/pricehunter.sqlite3"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("DATABASE_URL", "postgresql://user:example-secret@host/db"),
        ("DATABASE_URL", "sqlite:///:memory:"),
        ("DATABASE_URL", "sqlite:///data/file.db?mode=memory"),
        ("DATABASE_URL", "sqlite://///host/share/file.db"),
        ("LOG_LEVEL", "example-secret"),
        ("SMTP_PORT", "example-secret"),
        ("SMTP_PORT", "65536"),
    ],
)
def test_invalid_setting_is_redacted(
    field: str, value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = f"PRICEHUNTER_{field}"
    monkeypatch.setenv(key, value)

    with pytest.raises(SettingsError) as error:
        load_settings()

    assert error.value.issues[0][0] == key
    assert "example-secret" not in str(error.value)
    assert error.value.__context__ is None


def test_missing_dotenv_file(tmp_path: Path) -> None:
    with pytest.raises(SettingsError, match="choose an existing local dotenv file"):
        load_settings(env_file=tmp_path / "missing.env")


def test_example_dotenv() -> None:
    env_file = Path(__file__).resolve().parents[1] / ".env.example"
    assert load_settings(env_file=env_file).smtp_port == 587


def test_cli_config_errors_are_redacted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRICEHUNTER_SMTP_PORT", "example-secret")
    result = subprocess.run(
        [sys.executable, "-m", "app", "--check-config"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    assert "PRICEHUNTER_SMTP_PORT" in result.stderr
    assert "example-secret" not in result.stderr
