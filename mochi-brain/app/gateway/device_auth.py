"""Opt-in per-device native credentials. Never returns or logs bearer material."""

import hashlib
import json
import os
import re
import secrets


class DeviceCredentials:
    def __init__(self, keys=None):
        self._hashes = {
            name: hashlib.sha256(key.encode()).digest() for name, key in (keys or {}).items()
        }

    @classmethod
    def from_env(cls, enabled, environ=None, *, variable="MOCHI_BODY_KEYS"):
        if not enabled:
            return cls()
        env = os.environ if environ is None else environ
        try:
            keys = json.loads(env.get(variable, ""))
            if not isinstance(keys, dict) or not 1 <= len(keys) <= 8:
                raise ValueError
            for name, key in keys.items():
                if (
                    not re.fullmatch(r"body:[a-zA-Z0-9_.:-]{1,59}", name)
                    or not isinstance(key, str)
                    or not 32 <= len(key) <= 128
                    or any(ord(char) < 33 or ord(char) > 126 for char in key)
                ):
                    raise ValueError
            if len(set(keys.values())) != len(keys):
                raise ValueError
            return cls(keys)
        except (ValueError, TypeError):
            raise ValueError(
                f"Enabled service requires valid unique {variable} credentials"
            ) from None

    def overlaps(self, other):
        return bool(set(self._hashes.values()) & set(other._hashes.values()))

    def accepts(self, identity, authorization):
        expected = self._hashes.get(identity)
        if not authorization.startswith("Bearer ") or len(authorization) > 135:
            return False
        supplied = hashlib.sha256(authorization[7:].encode()).digest()
        return expected is not None and secrets.compare_digest(expected, supplied)
