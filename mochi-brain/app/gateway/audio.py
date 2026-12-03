"""XiaoZhi Opus frame packing only, NOT an Opus encoder/decoder.

v2 and v3 multibyte fields are in network byte order, verified against upstream C++.
Turn ownership must be negotiated in JSON; original headers contain no turn ID.
"""

import struct
from dataclasses import dataclass

MAX_AUDIO_BYTES = 65535


@dataclass(frozen=True)
class AudioPacket:
    opus: bytes
    timestamp_ms: int = 0


def encode_audio(packet: AudioPacket, version: int) -> bytes:
    size = len(packet.opus)
    if not 1 <= size <= MAX_AUDIO_BYTES or not 0 <= packet.timestamp_ms <= 0xFFFFFFFF:
        raise ValueError("Invalid audio size or timestamp")
    if version == 1:
        return packet.opus
    if version == 2:
        return struct.pack("!HHIII", 2, 0, 0, packet.timestamp_ms, size) + packet.opus
    if version == 3:
        return struct.pack("!BBH", 0, 0, size) + packet.opus
    raise ValueError("Unsupported binary version")


def decode_audio(data: bytes, version: int) -> AudioPacket:
    timestamp = 0
    if version == 1:
        payload = data
    elif version == 2:
        if len(data) < 16:
            raise ValueError("Truncated v2 header")
        ver, kind, reserved, timestamp, size = struct.unpack("!HHIII", data[:16])
        if (ver, kind, reserved) != (2, 0, 0) or size != len(data) - 16:
            raise ValueError("Invalid v2 frame")
        payload = data[16:]
    elif version == 3:
        if len(data) < 4:
            raise ValueError("Truncated v3 header")
        kind, reserved, size = struct.unpack("!BBH", data[:4])
        if kind != 0 or reserved != 0 or size != len(data) - 4:
            raise ValueError("Invalid v3 frame")
        payload = data[4:]
    else:
        raise ValueError("Unsupported binary version")
    if not 1 <= len(payload) <= MAX_AUDIO_BYTES:
        raise ValueError("Invalid audio payload size")
    return AudioPacket(payload, timestamp)
