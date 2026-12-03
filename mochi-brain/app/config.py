"""Explicit configuration loading: defaults < YAML < environment, no import side effects."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.persona.engine import PersonaConfig


class ProviderSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["mock", "http", "llm"] = "mock"
    additional_http_services: tuple[Literal["asr", "tts", "embedding", "rerank", "search"], ...] = (
        Field(default=(), json_schema_extra={"uniqueItems": True})
    )

    @model_validator(mode="after")
    def explicit_services(self):
        if len(self.additional_http_services) != len(set(self.additional_http_services)):
            raise ValueError("Duplicate additional HTTP service")
        if self.mode == "mock" and self.additional_http_services:
            raise ValueError("Additional HTTP services require llm or http mode")
        return self

    timeout_s: float = Field(default=3.0, gt=0, le=120, allow_inf_nan=False)
    max_retries: int = Field(default=1, ge=0, le=3)
    retry_delay_s: float = Field(default=0.02, ge=0, le=5, allow_inf_nan=False)
    mock_delay_s: float = Field(default=0.001, ge=0, le=1, allow_inf_nan=False)


class LibrarySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allow_external_documents: bool = False
    allow_external_memories: bool = False
    max_saved_turns: int = Field(default=500, ge=10, le=2000)


class BodySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = False
    allow_motion_requests: bool = False
    simulated: bool = True
    telemetry_timeout_s: float = Field(default=5, ge=1, le=30, allow_inf_nan=False)
    cancel_timeout_s: float = Field(default=2, ge=0.05, le=5, allow_inf_nan=False)


class OwnerSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = False


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    data_dir: Path = Path("data")
    event_queue_size: int = Field(default=32, ge=1, le=4096)
    event_timeout_s: float = Field(default=1.0, gt=0, le=60, allow_inf_nan=False)
    provider: ProviderSettings = Field(default_factory=ProviderSettings)
    persona: PersonaConfig = Field(default_factory=PersonaConfig)
    turn_timeout_s: float = Field(default=60, gt=0, le=120, allow_inf_nan=False)
    library: LibrarySettings = Field(default_factory=LibrarySettings)
    body: BodySettings = Field(default_factory=BodySettings)
    owner: OwnerSettings = Field(default_factory=OwnerSettings)


def load_settings(path: Path | None = None, environ: Mapping[str, str] | None = None) -> Settings:
    values = {}
    if path is not None:
        # Explicitly supplied missing files fail instead of silently changing configuration.
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if raw is not None and not isinstance(raw, dict):
            raise ValueError("Configuration must be a YAML mapping")
        values = raw or {}
    env = os.environ if environ is None else environ
    for key in ("LOG_LEVEL", "DATA_DIR", "EVENT_QUEUE_SIZE", "EVENT_TIMEOUT_S"):
        if f"MOCHI_{key}" in env:
            values[key.lower()] = env[f"MOCHI_{key}"]
    if "MOCHI_PROVIDER_MODE" in env:
        values["provider"] = {**values.get("provider", {}), "mode": env["MOCHI_PROVIDER_MODE"]}
    for variable, field in (
        ("MOCHI_BODY_ENABLED", "enabled"),
        ("MOCHI_BODY_ALLOW_MOTION", "allow_motion_requests"),
        ("MOCHI_BODY_SIMULATED", "simulated"),
    ):
        if variable in env:
            values["body"] = {**values.get("body", {}), field: env[variable]}
    if "MOCHI_OWNER_ENABLED" in env:
        values["owner"] = {**values.get("owner", {}), "enabled": env["MOCHI_OWNER_ENABLED"]}
    return Settings.model_validate(values)
