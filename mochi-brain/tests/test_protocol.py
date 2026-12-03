import json
from pathlib import Path
from uuid import uuid4

import jsonschema
import pytest
from pydantic import ValidationError

from app.gateway.audio import AudioPacket, decode_audio, encode_audio
from app.gateway.messages import downlink_adapter, uplink_adapter

ROOT = Path(__file__).resolve().parents[1]


def message(kind, payload, downstream=False):
    value = {
        "device_id": "test-device",
        "session_id": str(uuid4()),
        "turn_id": str(uuid4()),
        "type": kind,
        "payload": payload,
    }
    if downstream:
        value["simulated"] = True
    return value


@pytest.mark.parametrize(
    ("kind", "payload"),
    [
        ("text_input", {"text": "你好"}),
        ("voice_input", {"state": "start"}),
        ("wakeup", {}),
        ("touch", {"area": "head"}),
        ("battery_status", {"percent": 10}),
        ("temperature_status", {"celsius": 70, "safety_stop": True}),
        ("device_status", {"connected": True}),
        ("playback_status", {"state": "finished"}),
        ("action_result", {"command_id": str(uuid4()), "status": "rejected"}),
        ("interrupt", {"reason": "user"}),
    ],
)
def test_all_uplink_types_and_schema(kind, payload):
    parsed = uplink_adapter.validate_python(message(kind, payload))
    wire = parsed.model_dump(mode="json")
    assert uplink_adapter.validate_json(json.dumps(wire)) == parsed
    jsonschema.validate(
        wire, uplink_adapter.json_schema(), format_checker=jsonschema.FormatChecker()
    )


@pytest.mark.parametrize(
    ("kind", "payload"),
    [
        ("speech_audio", {"state": "start", "codec": "opus", "sample_rate": 24000}),
        ("expression", {"name": "smile"}),
        ("action", {"name": "wag_tail"}),
        ("behavior_plan", {"emotion": "gentle", "expression": {"name": "neutral"}}),
        ("cancel", {"reason": "safety"}),
        ("configuration", {"do_not_disturb": True}),
    ],
)
def test_all_downlink_types_and_schema(kind, payload):
    parsed = downlink_adapter.validate_python(message(kind, payload, True))
    jsonschema.validate(
        parsed.model_dump(mode="json"),
        downlink_adapter.json_schema(),
        format_checker=jsonschema.FormatChecker(),
    )


@pytest.mark.parametrize(
    ("kind", "payload", "downstream"),
    [
        ("action", {"name": "gpio", "pin": 1}, True),
        ("action", {"name": "wag_tail", "pwm": 255}, True),
        ("action", {"name": "nod", "duration_ms": 999999}, True),
        ("action", {"name": "nod", "intensity": 1.01}, True),
        ("action", {"name": "nod", "intensity": float("nan")}, True),
        ("touch", {"area": "head", "strength": -1}, False),
        ("battery_status", {"percent": 101}, False),
        ("temperature_status", {"celsius": 999}, False),
        ("text_input", {"text": ""}, False),
        ("voice_input", {"state": "start", "codec": "unknown"}, False),
        ("system", {"command": "shell"}, False),
    ],
)
def test_unsafe_or_invalid_messages_rejected(kind, payload, downstream):
    adapter = downlink_adapter if downstream else uplink_adapter
    with pytest.raises(ValidationError):
        adapter.validate_python(message(kind, payload, downstream))


@pytest.mark.parametrize(
    "change",
    [
        {"turn_id": None},
        {"protocol_version": "1.0"},
        {"device_id": "../../"},
        {"timestamp": "2026-11-27T12:00:00"},
        {"session_id": "not-a-uuid"},
        {"gpio": 2},
    ],
)
def test_envelope_rejects_bad_identity_and_turn(change):
    value = message("text_input", {"text": "fixture"}) | change
    with pytest.raises(ValidationError):
        uplink_adapter.validate_python(value)


def test_schema_also_requires_turn_id():
    value = message("action", {"name": "nod"}, True)
    del value["turn_id"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(value, downlink_adapter.json_schema())


@pytest.mark.parametrize(
    ("name", "adapter"),
    [
        ("uplink", uplink_adapter),
        ("downlink", downlink_adapter),
    ],
)
def test_checked_in_schema_matches_models(name, adapter):
    exported = json.loads((ROOT / "protocol" / f"{name}.schema.json").read_text())
    current = adapter.json_schema()
    current["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    assert exported == current


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        (1, "112233"),
        (2, "00020000000000000000002a00000003112233"),
        (3, "00000003112233"),
    ],
)
def test_binary_golden_bytes_network_order(version, expected):
    data = encode_audio(AudioPacket(b"\x11\x22\x33", 42), version)
    assert data.hex() == expected
    packet = decode_audio(data, version)
    assert packet.opus == b"\x11\x22\x33"
    assert packet.timestamp_ms == (42 if version == 2 else 0)


@pytest.mark.parametrize(
    ("version", "data"),
    [
        (1, b""),
        (2, b"\x00"),
        (3, b"\x00"),
        (4, b"test"),
        (2, bytes.fromhex("00020000000000000000002a00000004aabbcc")),
        (3, bytes.fromhex("01000003aabbcc")),
        (3, bytes.fromhex("00010003aabbcc")),
        (3, bytes.fromhex("00000004aabbcc")),
    ],
)
def test_malformed_binary_rejected(version, data):
    with pytest.raises(ValueError):
        decode_audio(data, version)


@pytest.mark.parametrize(
    ("packet", "version"),
    [
        (AudioPacket(b""), 1),
        (AudioPacket(b"a" * 65536), 2),
        (AudioPacket(b"a", -1), 2),
        (AudioPacket(b"a"), 4),
    ],
)
def test_invalid_binary_encode(packet, version):
    with pytest.raises(ValueError):
        encode_audio(packet, version)
