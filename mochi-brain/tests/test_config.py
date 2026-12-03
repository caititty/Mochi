from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import load_settings


def test_default_configuration_and_env_precedence(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text("log_level: DEBUG\ndata_dir: local\nprovider:\n  timeout_s: 2\n")
    settings = load_settings(config, {"MOCHI_LOG_LEVEL": "WARNING", "MOCHI_DATA_DIR": "private"})
    assert settings.log_level == "WARNING"
    assert settings.data_dir == Path("private")
    assert settings.provider.timeout_s == 2
    assert load_settings(environ={}).provider.mode == "mock"


@pytest.mark.parametrize(
    "content",
    [
        "[]",
        "unknown: true",
        "provider:\n  mode: paid",
        "provider:\n  timeout_s: 0",
        "provider:\n  timeout_s: .nan",
        "event_queue_size: 0",
        "provider:\n  api_key: secret",
    ],
)
def test_invalid_configuration_fails_closed(tmp_path, content):
    path = tmp_path / "config.yaml"
    path.write_text(content)
    with pytest.raises((ValueError, ValidationError)):
        load_settings(path, {})


def test_missing_explicit_config_is_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_settings(tmp_path / "absent", {})


def test_api_keys_never_enter_public_settings():
    settings = load_settings(environ={"MOCHI_LLM_API_KEY": "secret-fixture"})
    assert "secret-fixture" not in settings.model_dump_json()
