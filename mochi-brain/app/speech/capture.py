from dataclasses import dataclass, field
from time import perf_counter

from app.gateway.frames import PCMInput
from app.gateway.messages import UpVoice
from app.speech.pcm import EnergyVAD


@dataclass
class VoiceCapture:
    event: UpVoice
    started: float = field(default_factory=perf_counter)
    pcm: bytearray = field(default_factory=bytearray)
    vad: EnergyVAD = field(default_factory=EnergyVAD)
    sequence: int = 0
    timestamp_ms: int = -1

    def feed(self, frame: PCMInput) -> str | None:
        if frame.sequence != self.sequence or frame.timestamp_ms < self.timestamp_ms:
            raise ValueError("Out-of-order PCM frame")
        if len(frame.data) % 2 or len(self.pcm) + len(frame.data) > 480000:
            raise ValueError("Capture audio budget exceeded")
        self.sequence += 1
        self.timestamp_ms = frame.timestamp_ms
        self.pcm.extend(frame.data)
        endpoint = self.vad.feed(frame.data)
        if len(self.pcm) >= 480000:
            return "limit"
        return "silence" if endpoint else None
