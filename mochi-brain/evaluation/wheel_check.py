"""Install the built wheel offline in a temporary environment and run outside the checkout."""

import argparse
import asyncio
import json
import os
import socket
import sys
import tempfile
import zipfile
from pathlib import Path
from uuid import uuid4

import httpx
from phase6_network import Client

ROOT = Path(__file__).resolve().parents[1]


async def command(args, cwd, env, log_path):
    with log_path.open("w") as log:
        process = await asyncio.create_subprocess_exec(
            *map(str, args), cwd=cwd, env=env, stdout=log, stderr=asyncio.subprocess.STDOUT
        )
        try:
            await asyncio.wait_for(process.wait(), 90)
        except BaseException:
            if process.returncode is None:
                process.kill()
                await process.wait()
            raise
        assert process.returncode == 0, f"Wheel check failed: {log_path.name}"
    return log_path.read_text()


async def run(wheel, output):
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        assert "app/_web/index.html" in names
        assert not any(".env" in name or name.endswith((".key", ".sqlite3")) for name in names)
    with tempfile.TemporaryDirectory(prefix="mochi-wheel-check-") as temporary:
        directory = await asyncio.to_thread(Path(temporary).resolve)
        # uv stores installed wheel contents unpacked. Rezip those exact cached
        # wheels for an offline --no-index install, independent of cached index metadata.
        wheelhouse = directory / "wheelhouse"
        wheelhouse.mkdir()
        for package in (ROOT / ".cache/uv/wheels-v6/pypi").iterdir():
            if not package.is_dir():
                continue
            for cached in package.iterdir():
                if not cached.is_dir() or not list(cached.glob("*.dist-info/WHEEL")):
                    continue
                name = package.name.replace("-", "_") + "-" + cached.name + ".whl"
                with zipfile.ZipFile(wheelhouse / name, "w", zipfile.ZIP_DEFLATED) as archive:
                    for path in cached.rglob("*"):
                        if path.is_file():
                            archive.write(path, str(path.relative_to(cached)))
        environment = directory / "env"
        work = directory / "work"
        work.mkdir()
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in {"PYTHONPATH", "PYTHONHOME"}
        }
        env.update(
            MOCHI_PROVIDER_MODE="mock",
            MOCHI_BODY_ENABLED="false",
            MOCHI_OWNER_ENABLED="false",
            MOCHI_DATA_DIR=str(directory / "data"),
            UV_CACHE_DIR=str(ROOT / ".cache/uv"),
        )
        await command(
            ["uv", "venv", environment, "--python", sys.executable], work, env, output / "venv.log"
        )
        python = environment / "bin/python"
        await command(
            [
                "uv",
                "pip",
                "install",
                "--offline",
                "--no-index",
                "--find-links",
                wheelhouse,
                "--python",
                python,
                wheel,
            ],
            work,
            env,
            output / "install.log",
        )
        module = json.loads(
            await command(
                [python, "-c", 'import app,json;print(json.dumps({"file":app.__file__}))'],
                work,
                env,
                output / "module.log",
            )
        )
        assert Path(module["file"]).is_relative_to(environment)
        doctor = json.loads(
            await command([python, "-m", "app.cli", "doctor"], work, env, output / "doctor.log")
        )
        assert doctor["passed"] and not doctor["source_checkout"]
        await command([python, "-m", "app.cli", "smoke"], work, env, output / "smoke.log")
        await command(
            [python, "-m", "app.cli", "schema", "--output-dir", str(directory / "schemas")],
            work,
            env,
            output / "schema.log",
        )
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        log = (output / "server.log").open("w")
        process = await asyncio.create_subprocess_exec(
            str(python),
            "-m",
            "app.cli",
            "serve",
            "--port",
            str(port),
            cwd=work,
            env=env,
            stdout=log,
            stderr=asyncio.subprocess.STDOUT,
        )
        client = None
        try:
            async with httpx.AsyncClient(trust_env=False) as http:
                for _ in range(100):
                    if process.returncode is not None:
                        raise RuntimeError("Installed server exited")
                    try:
                        if (await http.get(base + "/health")).status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    await asyncio.sleep(0.05)
                else:
                    raise TimeoutError("Installed server startup")
                page = await http.get(base + "/")
                assert page.status_code == 200 and "/assets/" in page.text
            client = await Client(base, "wheel-fixture").open()
            await client.send("text_input", {"text": "你好"}, str(uuid4()))
            plan = await client.until("behavior_plan")
            await client.finish()
            assert plan["payload"]["text"].startswith("[Mock]")
            document = await client.request(
                {
                    "op": "document_import",
                    "name": "wheel-notes.txt",
                    "text": "安装包的校验代号是薄荷九号。",
                }
            )
            assert document["chunks"] > 0
            answer = await client.request({"op": "knowledge_query", "query": "校验代号"})
            assert "薄荷九号" in answer["text"]
        finally:
            if client:
                await client.close()
            if process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), 5)
                except TimeoutError:
                    process.kill()
                    await process.wait()
            log.close()
        return {
            "passed": True,
            "wheel": wheel.name,
            "version": doctor["version"],
            "offline_install": True,
            "dependencies_from_existing_wheel_cache": True,
            "isolated_environment": True,
            "outside_checkout": True,
            "packaged_frontend": True,
            "doctor_smoke_schema": True,
            "websocket_chat": True,
            "isolated_document_worker": True,
            "real_api_calls": 0,
            "user_data_used": False,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result = asyncio.run(run(args.wheel.resolve(), args.output_dir))
    (args.output_dir / "wheel-check.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
