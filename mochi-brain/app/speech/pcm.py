import math
import struct
from dataclasses import dataclass
from uuid import UUID

HEADER = struct.Struct("!4sBBH16sIII")
MAX_PCM_BYTES = 6400


@dataclass(frozen=True)
class PCMFrame:
    turn_id: UUID
    sequence: int
    timestamp_ms: int
    data: bytes


def pack_pcm(frame: PCMFrame) -> bytes:
    if not 0 < len(frame.data) <= MAX_PCM_BYTES or len(frame.data) % 2:
        raise ValueError("Invalid mono s16le frame length")
    return (
        HEADER.pack(
            b"MCHI",
            1,
            1,
            0,
            frame.turn_id.bytes,
            frame.sequence,
            frame.timestamp_ms,
            len(frame.data),
        )
        + frame.data
    )


def unpack_pcm(raw: bytes) -> PCMFrame:
    if len(raw) < HEADER.size:
        raise ValueError("Truncated Mochi audio header")
    magic, version, codec, reserved, turn, seq, timestamp, size = HEADER.unpack(raw[:36])
    if (magic, version, codec, reserved) != (b"MCHI", 1, 1, 0) or size != len(raw) - 36:
        raise ValueError("Unsupported or malformed Mochi PCM envelope")
    if not 0 < size <= MAX_PCM_BYTES or size % 2:
        raise ValueError("Invalid PCM length")
    return PCMFrame(UUID(bytes=turn), seq, timestamp, raw[36:])


class EnergyVAD:
    """Simple RMS endpointing, not neural VAD, AEC or wake-word detection."""

    def __init__(self, sample_rate: int = 16000, threshold: float = 0.015):
        self.sample_rate, self.threshold = sample_rate, threshold
        self.voiced_ms = 0.0
        self.silence_ms = 0.0
        self.has_speech = False

    def feed(self, pcm: bytes) -> bool:
        if not pcm or len(pcm) % 2:
            raise ValueError("PCM must contain whole int16 samples")
        values = struct.unpack(f"<{len(pcm) // 2}h", pcm)
        rms = math.sqrt(sum(v * v for v in values) / len(values)) / 32768
        duration = len(values) * 1000 / self.sample_rate
        if rms >= self.threshold:
            self.voiced_ms += duration
            self.silence_ms = 0
            self.has_speech = self.voiced_ms >= 120
        elif self.has_speech:
            self.silence_ms += duration
        return self.has_speech and self.silence_ms >= 600


class SentenceSplitter:
    def __init__(self, max_chars: int = 100):
        self.buffer = ""
        self.max_chars = max_chars

    def feed(self, delta: str) -> list[str]:
        sentences = []
        for char in delta:
            self.buffer += char
            if char in "。！？!?\n" or len(self.buffer) >= self.max_chars:
                if self.buffer.strip():
                    sentences.append(self.buffer.strip())
                self.buffer = ""
        return sentences

    def finish(self) -> list[str]:
        tail, self.buffer = self.buffer.strip(), ""
        return [tail] if tail else []
