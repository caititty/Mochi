"""Provision local-network TLS certificates (ECDSA P-256) and isolated Body credentials.

Generates:
- certs/body-lan/ca.pem, ca.key (0600)
- certs/body-lan/server.pem, server.key (0600) with LAN IP + hostname + loopback SANs
- certs/body-lan/device-client.env (0600) containing MOCHI_BODY_DEVICE_KEY for Body side
- certs/body-lan/connection-info.json (non-secret metadata & SHA-256 fingerprints)
- .env.body.local (0600) containing MOCHI_BODY_KEYS for Brain side

Never prints or logs secret key material, and never touches .env.llm.local.
"""

import argparse
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            candidate = probe.getsockname()[0]
            addr = ipaddress.ip_address(candidate)
            if not addr.is_loopback and not addr.is_unspecified:
                return str(addr)
    except OSError:
        pass
    out = subprocess.run(
        ["ifconfig"], capture_output=True, text=True, check=False, timeout=5
    ).stdout
    for match in re.findall(r"\binet (\d+\.\d+\.\d+\.\d+)\b", out):
        addr = ipaddress.ip_address(match)
        if addr.is_private and not addr.is_loopback and not str(addr).startswith("198.18."):
            return str(addr)
    raise RuntimeError("Could not detect an active private LAN IPv4 address; pass --lan-ip")


def detect_hostname() -> str:
    res = subprocess.run(
        ["scutil", "--get", "LocalHostName"],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    name = res.stdout.strip()
    if name and re.fullmatch(r"[A-Za-z0-9-]+", name):
        return name
    raw = socket.gethostname().removesuffix(".local")
    return raw if re.fullmatch(r"[A-Za-z0-9-]+", raw) else "mochi-mac"


def write_private_file(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, content.encode("utf-8"))
    finally:
        os.close(fd)
    path.chmod(0o600)


def run_openssl(args: list[str]):
    exe = shutil.which("openssl")
    if not exe:
        raise RuntimeError("openssl executable is required")
    subprocess.run(
        [exe, *args],
        check=True,
        timeout=15,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def provision(
    base_dir: Path = ROOT,
    *,
    lan_ip: str | None = None,
    hostname: str | None = None,
    port: int = 8443,
    device_id: str = "body:mochi-001",
    days: int = 365,
    rotate_key: bool = False,
) -> dict:
    if not re.fullmatch(r"body:[a-zA-Z0-9_.:-]{1,59}", device_id):
        raise ValueError("Invalid body device_id")
    if not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    resolved_ip = str(ipaddress.ip_address(lan_ip or detect_lan_ip()))
    host_label = hostname or detect_hostname()
    local_dns = host_label if host_label.endswith(".local") else f"{host_label}.local"
    short_dns = host_label.removesuffix(".local")

    cert_dir = base_dir / "certs/body-lan"
    cert_dir.mkdir(parents=True, exist_ok=True)
    ca_key, ca_cert = cert_dir / "ca.key", cert_dir / "ca.pem"
    srv_key, srv_csr, srv_cert = (
        cert_dir / "server.key",
        cert_dir / "server.csr",
        cert_dir / "server.pem",
    )
    ext_file = cert_dir / "server.ext"

    run_openssl(["ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(ca_key)])
    ca_key.chmod(0o600)
    run_openssl(
        [
            "req",
            "-new",
            "-x509",
            "-sha256",
            "-days",
            str(days),
            "-key",
            str(ca_key),
            "-subj",
            "/CN=Mochi Brain Local Body CA",
            "-addext",
            "basicConstraints=critical,CA:TRUE,pathlen:0",
            "-addext",
            "keyUsage=critical,keyCertSign,cRLSign",
            "-out",
            str(ca_cert),
        ]
    )

    run_openssl(["ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(srv_key)])
    srv_key.chmod(0o600)
    run_openssl(
        [
            "req",
            "-new",
            "-sha256",
            "-key",
            str(srv_key),
            "-subj",
            f"/CN={resolved_ip}",
            "-out",
            str(srv_csr),
        ]
    )

    san_items = [f"IP:{resolved_ip}"]
    if resolved_ip != "127.0.0.1":
        san_items.append("IP:127.0.0.1")
    for dns_name in dict.fromkeys([local_dns, short_dns, "localhost"]):
        san_items.append(f"DNS:{dns_name}")
    san = ",".join(san_items)
    ext_file.write_text(
        "basicConstraints=critical,CA:FALSE\n"
        "keyUsage=critical,digitalSignature\n"
        "extendedKeyUsage=serverAuth\n"
        f"subjectAltName={san}\n"
        "subjectKeyIdentifier=hash\n"
        "authorityKeyIdentifier=keyid,issuer\n",
        encoding="utf-8",
    )
    run_openssl(
        [
            "x509",
            "-req",
            "-in",
            str(srv_csr),
            "-CA",
            str(ca_cert),
            "-CAkey",
            str(ca_key),
            "-CAcreateserial",
            "-out",
            str(srv_cert),
            "-days",
            str(days),
            "-sha256",
            "-extfile",
            str(ext_file),
        ]
    )
    for temp in (srv_csr, ext_file, cert_dir / "ca.srl"):
        temp.unlink(missing_ok=True)

    brain_env_path = base_dir / ".env.body.local"
    body_env_path = cert_dir / "device-client.env"
    existing_key = None
    if not rotate_key and brain_env_path.is_file() and (brain_env_path.stat().st_mode & 0o077) == 0:
        from app.local_env import load_private_env

        parsed: dict[str, str] = {}
        load_private_env(brain_env_path, parsed)
        if "MOCHI_BODY_KEYS" in parsed:
            loaded = json.loads(parsed["MOCHI_BODY_KEYS"])
            if isinstance(loaded, dict) and isinstance(loaded.get(device_id), str):
                existing_key = loaded[device_id]

    device_key = existing_key or secrets.token_urlsafe(32)
    keys_json = json.dumps({device_id: device_key}, separators=(",", ":"))
    write_private_file(
        brain_env_path,
        "# Owner-only Brain Body device credentials (never commit or share with LLM config)\n"
        f"MOCHI_BODY_KEYS='{keys_json}'\n",
    )
    write_private_file(
        body_env_path,
        "# Owner-only single-device credential for Mochi Body client/ESP32 provisioning\n"
        f"MOCHI_BODY_DEVICE_KEY={device_key}\n",
    )

    now = datetime.now(UTC)
    info = {
        "brain_version": "0.8.0",
        "envelope": "0.1-draft",
        "transport_profile": "mochi-body-v1-draft",
        "lan_ip": resolved_ip,
        "hostname_local": local_dns,
        "port": port,
        "wss_url": f"wss://{resolved_ip}:{port}/ws/body",
        "wss_hostname_url": f"wss://{local_dns}:{port}/ws/body",
        "device_id": device_id,
        "san": san_items,
        "key_algorithm": "ECDSA-P256",
        "ca_cert_path": str(ca_cert.resolve()),
        "ca_cert_sha256": hashlib.sha256(ca_cert.read_bytes()).hexdigest(),
        "server_cert_path": str(srv_cert.resolve()),
        "server_cert_sha256": hashlib.sha256(srv_cert.read_bytes()).hexdigest(),
        "brain_env_file": str(brain_env_path.resolve()),
        "body_device_env_file": str(body_env_path.resolve()),
        "issued_at": now.isoformat(),
        "expires_approx": (now + timedelta(days=days)).isoformat(),
        "credentials_included_in_this_file": False,
    }
    (cert_dir / "connection-info.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lan-ip", help="Explicit Mac LAN IPv4 address")
    parser.add_argument("--hostname", help="Mac local hostname")
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--device-id", default="body:mochi-001")
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--rotate-key", action="store_true")
    args = parser.parse_args()
    info = provision(
        ROOT,
        lan_ip=args.lan_ip,
        hostname=args.hostname,
        port=args.port,
        device_id=args.device_id,
        days=args.days,
        rotate_key=args.rotate_key,
    )
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
