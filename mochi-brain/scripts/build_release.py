"""Build a portable public source bundle; deliberately exclude credentials and user data."""

import argparse
import hashlib
import json
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = (
    "app",
    "config",
    "protocol",
    "docs",
    "tests",
    "scripts",
    "simulator/src",
    "simulator/tests",
    "simulator/dist",
)
FILES = (
    "README.md",
    "evaluation/README.md",
    "pyproject.toml",
    "uv.lock",
    ".env.example",
    ".gitignore",
    "simulator/package.json",
    "simulator/package-lock.json",
    "simulator/tsconfig.json",
    "simulator/tsconfig.app.json",
    "simulator/tsconfig.node.json",
    "simulator/vite.config.ts",
    "simulator/index.html",
    "simulator/README.md",
)


def public_files():
    paths = {ROOT / name for name in FILES if (ROOT / name).is_file()}
    for directory in DIRECTORIES:
        paths.update(path for path in (ROOT / directory).rglob("*") if path.is_file())
    paths.update((ROOT / "evaluation").glob("*.py"))
    paths.update((ROOT / "evaluation/fixtures").glob("*.json"))
    for directory in ("data", "knowledge", "assets"):
        path = ROOT / directory / ".gitkeep"
        if path.exists():
            paths.add(path)
    return sorted(
        path
        for path in paths
        if not any(
            part in {"__pycache__", ".cache", ".venv", "node_modules", "_web"}
            or (part.startswith(".env") and part != ".env.example")
            for part in path.relative_to(ROOT).parts
        )
        and path.suffix not in {".pyc", ".key", ".pem", ".p12", ".pfx", ".log", ".sqlite3", ".db"}
    )


def build(output):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    prefix = f"mochi-brain-{version}"
    if not (ROOT / "simulator/dist/index.html").is_file():
        raise ValueError("Build the simulator before creating a release")
    paths = public_files()
    evidence = ROOT / "evaluation/releases" / version
    paths = sorted(
        set(paths)
        | {
            path
            for path in evidence.rglob("*")
            if path.is_file() and path.suffix in {".json", ".md", ".xml", ".log"}
        }
    )
    files = {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths
    }
    manifest = {
        "version": version,
        "files": files,
        "credentials_included": False,
        "user_data_included": False,
    }
    output.mkdir(parents=True, exist_ok=True)
    destination = output / f"{prefix}-source.zip"
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, arcname=f"{prefix}/{path.relative_to(ROOT)}")
        archive.writestr(
            f"{prefix}/RELEASE-MANIFEST.json",
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        )
    return {
        "archive": str(destination),
        "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
        "files": len(paths),
        "version": version,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "delivery")
    args = parser.parse_args()
    print(json.dumps(build(args.output_dir)))


if __name__ == "__main__":
    main()
