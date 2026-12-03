import asyncio
from collections.abc import Awaitable, Callable
from uuid import UUID

from app.providers.base import AudioChunk
from app.speech.pcm import PCMFrame, pack_pcm


class AudioOutput:
    """Eight frames in flight; credits return only when the client finishes playback."""

    def __init__(
        self,
        turn_id: UUID,
        send: Callable[[bytes], Awaitable[None]],
        *,
        max_frame_bytes: int = 6400,
    ):
        if not 320 <= max_frame_bytes <= 6400 or max_frame_bytes % 2:
            raise ValueError("Invalid PCM frame limit")
        self.max_frame_bytes = max_frame_bytes
        self.turn_id, self.send = turn_id, send
        self.credits = asyncio.Semaphore(8)
        self.pending: set[int] = set()
        self.drained = asyncio.Event()
        self.drained.set()
        self.sequence = 0
        self.samples = 0
        self.sample_rate: int | None = None

    async def push(self, chunk: AudioChunk):
        if chunk.codec != "pcm_s16le" or len(chunk.data) % 2:
            raise ValueError("Network playback requires mono PCM s16le")
        if self.sample_rate is not None and self.sample_rate != chunk.sample_rate:
            raise ValueError("Cannot change playback sample rate within a turn")
        self.sample_rate = chunk.sample_rate
        # Bound every frame to 100 ms even if an adapter yields large HTTP chunks.
        frame_size = min(self.max_frame_bytes, self.sample_rate // 10 * 2)
        for offset in range(0, len(chunk.data), frame_size):
            data = chunk.data[offset : offset + frame_size]
            await asyncio.wait_for(self.credits.acquire(), 5)
            sequence = self.sequence
            self.sequence += 1
            self.pending.add(sequence)
            self.drained.clear()
            packet = PCMFrame(self.turn_id, sequence, self.samples * 1000 // self.sample_rate, data)
            self.samples += len(data) // 2
            await self.send(pack_pcm(packet))

    def acknowledge(self, sequence: int) -> bool:
        if not self.pending or sequence != min(self.pending):
            return False
        self.pending.remove(sequence)
        self.credits.release()
        if not self.pending:
            self.drained.set()
        return True

    async def finish(self):
        await asyncio.wait_for(self.drained.wait(), 5)
