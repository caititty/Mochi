"""Explicit private environment file loading; no shell evaluation or automatic discovery."""

import os
import re
from pathlib import Path


def load_private_env(path: Path, environ=None):
    env = os.environ if environ is None else environ
    try:
        if path.stat().st_mode & 0o077:
            raise ValueError(
                "Private environment file must have owner-only permissions (chmod 600)"
            )
        with path.open("rb") as stream:
            content = stream.read(65537)
        if len(content) > 65536:
            raise ValueError("Private environment file exceeds size limit")
        raw = content.decode("utf-8")
    except (OSError, UnicodeError):
        raise ValueError("Cannot read the private environment file") from None
    values = {}
    for number, line in enumerate(raw.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if (
            not separator
            or not re.fullmatch(r"MOCHI_[A-Z0-9_]+", key)
            or key in values
            or "\0" in value
        ):
            raise ValueError(f"Invalid private environment entry at line {number}")
        if value.startswith(('"', "'")):
            if len(value) < 2 or value[-1] != value[0]:
                raise ValueError(f"Invalid private environment entry at line {number}")
            value = value[1:-1]
        values[key] = value
    # Parse fully before changing the process; real environment retains precedence.
    for key, value in values.items():
        env.setdefault(key, value)
