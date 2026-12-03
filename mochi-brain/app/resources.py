"""Resolve source and wheel resources without depending on the launch directory."""

from pathlib import Path


def source_root():
    root = Path(__file__).resolve().parents[1]
    return root if (root / "pyproject.toml").is_file() and (root / "tests").is_dir() else None


def frontend_root():
    source = source_root()
    if source and (source / "simulator/dist/index.html").is_file():
        return source / "simulator/dist"
    return Path(__file__).resolve().parent / "_web"
