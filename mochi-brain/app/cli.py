import argparse
import asyncio
import json
import sys
from pathlib import Path

from pydantic import TypeAdapter

from app.config import load_settings
from app.foundation import run_smoke
from app.gateway.body_models import BodyHello, BodyStatus
from app.gateway.messages import downlink_adapter, uplink_adapter
from app.gateway.websocket import ClientHello, SessionRequest
from app.library.models import LibraryRequest
from app.observability import configure_logging


def main():
    parser = argparse.ArgumentParser(description="Mochi Brain local utilities")
    parser.add_argument(
        "command", choices=["smoke", "schema", "serve", "evaluate", "owner", "check-llm", "doctor"]
    )
    parser.add_argument("--config", type=Path)
    parser.add_argument("--env-file", type=Path, help="Explicit owner-only MOCHI environment file")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--host", default="127.0.0.1", help="serve bind IP; non-loopback requires TLS"
    )
    parser.add_argument("--tls-cert", type=Path, help="serve certificate chain PEM")
    parser.add_argument("--tls-key", type=Path, help="serve private key PEM")
    parser.add_argument("--https", action="store_true", help="owner: use HTTPS with system trust")
    parser.add_argument("--tls-ca", type=Path, help="owner: HTTPS with explicit CA trust")
    parser.add_argument("--output-dir", type=Path, help="Schema directory or evaluation runs root")
    parser.add_argument("--suite", choices=["local", "full"], default="full")
    parser.add_argument("--device-id", help="Body identity for local owner management")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--request", type=Path, help="Library request JSON file for owner command")
    source.add_argument("--file", type=Path, help="Document to import for owner command")
    parser.add_argument(
        "--expected-version", type=int, help="Current version when replacing a document"
    )
    args = parser.parse_args()
    if args.command != "serve" and (args.tls_cert or args.tls_key or args.host != "127.0.0.1"):
        parser.error("--host/--tls-cert/--tls-key are only available for serve")
    if args.command != "owner" and (args.https or args.tls_ca):
        parser.error("--https/--tls-ca are only available for owner")
    if args.env_file:
        if args.command not in {"serve", "owner", "check-llm", "doctor"}:
            parser.error("--env-file requires serve, owner, check-llm or doctor")
        from app.local_env import load_private_env

        try:
            load_private_env(args.env_file)
        except ValueError as error:
            parser.error(str(error))
    if args.command == "owner":
        if args.config:
            parser.error("owner connects to the running local service; --config is not accepted")
        if args.expected_version is not None and not args.file:
            parser.error("--expected-version requires --file")
        from app.owner.client import run_owner

        try:
            result = asyncio.run(run_owner(args))
        except (ValueError, OSError) as error:
            print(
                str(error) if isinstance(error, ValueError) else "Cannot read owner input file",
                file=sys.stderr,
            )
            raise SystemExit(1) from None
        print(json.dumps(result, ensure_ascii=False))
        return
    if args.command == "evaluate":
        from app.resources import source_root

        if source_root() is None:
            parser.error("evaluate requires the source distribution with tests and fixtures")
        if args.config:
            parser.error("evaluate uses bundled synthetic settings; --config is not accepted")
        from app.evaluation.runner import run_evaluation

        report, directory = run_evaluation(args.output_dir, args.suite)
        print(
            json.dumps(
                {
                    "passed": report["passed"],
                    "suite": report["suite"],
                    "report": str(directory / "report.md"),
                },
                ensure_ascii=False,
            )
        )
        raise SystemExit(0 if report["passed"] else 1)
    settings = load_settings(args.config)
    configure_logging(settings.log_level)
    if args.command == "doctor":
        from app.diagnostics import diagnose

        result = diagnose(settings)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(0 if result["passed"] else 1)
    if args.command == "check-llm":
        from app.providers.policy import ProviderError
        from app.providers.probe import check_llm

        try:
            result = asyncio.run(check_llm(settings.provider))
        except (ValueError, ProviderError):
            print(
                json.dumps(
                    {
                        "passed": False,
                        "error": "LLM check failed; verify endpoint, model, key and timeout",
                    }
                )
            )
            raise SystemExit(1) from None
        print(json.dumps(result, ensure_ascii=False))
        return
    if args.command == "schema":
        schemas = {
            "owner-library-request": TypeAdapter(LibraryRequest).json_schema(),
            "body-hello": BodyHello.model_json_schema(),
            "body-status": BodyStatus.model_json_schema(),
            "uplink": uplink_adapter.json_schema(),
            "downlink": downlink_adapter.json_schema(),
            "client-hello": ClientHello.model_json_schema(),
            "session-request": SessionRequest.model_json_schema(),
        }
        for schema in schemas.values():
            schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        if args.output_dir:
            args.output_dir.mkdir(parents=True, exist_ok=True)
            for name, schema in schemas.items():
                (args.output_dir / f"{name}.schema.json").write_text(
                    json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
        else:
            json.dump(schemas, sys.stdout, ensure_ascii=False, indent=2)
            print()
    elif args.command == "smoke":
        print(json.dumps(asyncio.run(run_smoke(settings)), ensure_ascii=False, indent=2))
    else:
        import uvicorn

        from app.main import create_app
        from app.transport import server_options

        try:
            options = server_options(args.host, args.port, cert=args.tls_cert, key=args.tls_key)
        except ValueError as error:
            parser.error(str(error))
        uvicorn.run(
            create_app(settings),
            **options,
            ws_max_size=65536,
            ws_ping_interval=20,
            ws_ping_timeout=20,
        )


if __name__ == "__main__":
    main()
