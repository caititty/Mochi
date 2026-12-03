from typing import Literal

from pydantic import Field

from app.gateway.messages import StrictModel, TurnEnvelope


class PCMInput(StrictModel):
    sequence: int = Field(ge=0)
    timestamp_ms: int = Field(ge=0)
    data: bytes = Field(min_length=2, max_length=1920)


class AudioFrameEvent(TurnEnvelope):
    """Internal normalized binary event; never accepted as JSON on the wire."""

    type: Literal["audio_frame"] = "audio_frame"
    payload: PCMInput


class TickPayload(StrictModel):
    seconds: float = Field(gt=0, le=86400)


class CompanionTickEvent(TurnEnvelope):
    type: Literal["companion_tick"] = "companion_tick"
    payload: TickPayload


class FileImport(StrictModel):
    name: str = Field(min_length=1, max_length=128)
    data: bytes = Field(min_length=1, max_length=5 * 1024 * 1024)
    allow_external: bool = False
    expected_version: int | None = Field(default=None, ge=1)
    category: Literal["general", "study", "work", "life"] = "general"


class DocumentImportEvent(TurnEnvelope):
    type: Literal["document_file"] = "document_file"
    payload: FileImport
