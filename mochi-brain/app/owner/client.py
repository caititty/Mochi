"""Local CLI client. No secret command arguments, environment proxy or redirects."""

import json
import os
import re
from urllib.parse import quote

import httpx

from app.gateway.device_auth import DeviceCredentials
from app.owner.api import request_adapter
from app.rag.documents import MAX_BYTES, filename
from app.transport import client_context


async def run_owner(args):
    if not args.device_id or not re.fullmatch(r"body:[a-zA-Z0-9_.:-]{1,59}", args.device_id):
        raise ValueError("Supply a valid --device-id body:<id>")
    DeviceCredentials.from_env(True, variable="MOCHI_OWNER_KEYS")
    key = json.loads(os.environ["MOCHI_OWNER_KEYS"]).get(args.device_id)
    if key is None:
        raise ValueError("No owner credential configured for this device")
    if not 1 <= args.port <= 65535:
        raise ValueError("Invalid local port")
    headers = {"Authorization": "Bearer " + key}
    use_https = getattr(args, "https", False) or getattr(args, "tls_ca", None) is not None
    protocol = "https" if use_https else "http"
    verify = client_context(getattr(args, "tls_ca", None)) if use_https else True
    root = f"{protocol}://127.0.0.1:{args.port}/api/owner/{quote(args.device_id, safe='')}"
    if args.request:
        with args.request.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError("Request exceeds size limit")
        try:
            data = request_adapter.validate_json(raw)
        except ValueError:
            raise ValueError("Invalid library request JSON") from None
        url = root + "/library"
        body = data.model_dump_json().encode()
        headers["Content-Type"] = "application/json"
    elif args.file:
        name = filename(args.file.name)
        with args.file.open("rb") as stream:
            body = stream.read(MAX_BYTES + 1)
        if not body or len(body) > MAX_BYTES:
            raise ValueError("Document is empty or exceeds 5 MiB")
        url = root + "/import"
        headers.update(
            {"Content-Type": "application/octet-stream", "X-Document-Name": quote(name, safe="")}
        )
        if args.expected_version is not None:
            if args.expected_version < 1:
                raise ValueError("Invalid expected document version")
            headers["X-Document-Version"] = str(args.expected_version)
    else:
        raise ValueError("Supply --request FILE or --file DOCUMENT")
    try:
        async with httpx.AsyncClient(
            trust_env=False, follow_redirects=False, timeout=25, verify=verify
        ) as client:
            response = await client.post(url, headers=headers, content=body)
        if response.status_code != 200:
            raise ValueError(f"Owner request failed (HTTP {response.status_code})")
        return response.json()
    except httpx.HTTPError:
        raise ValueError("Cannot reach local owner service") from None
