"""Explicit bind/TLS policy for the executable; ASGI app imports never open sockets."""

import ipaddress
import os
import ssl
from pathlib import Path


def client_context(ca_file: Path | None = None) -> ssl.SSLContext:
    # Construct explicitly so ambient SSLKEYLOGFILE does not enable session-key logging.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    if ca_file is None:
        context.load_default_certs(ssl.Purpose.SERVER_AUTH)
    else:
        try:
            context.load_verify_locations(cafile=ca_file)
        except (OSError, ValueError):
            raise ValueError("Cannot load the configured TLS trust file") from None
    return context


def server_options(host="127.0.0.1", port=8000, *, cert=None, key=None, environ=None):
    host = "127.0.0.1" if host == "localhost" else host
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        raise ValueError("Bind host must be localhost or an explicit IP address") from None
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    if bool(cert) != bool(key):
        raise ValueError("TLS requires both --tls-cert and --tls-key")
    if not address.is_loopback and not cert:
        raise ValueError("Non-loopback listeners require an explicit TLS certificate and key")
    options = {"host": str(address), "port": port, "proxy_headers": False}
    if cert:
        env = os.environ if environ is None else environ
        try:
            certificate = Path(cert).resolve(strict=True)
            private_key = Path(key).resolve(strict=True)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            # Always use a callback: an encrypted key must fail, never prompt or hang.
            context.load_cert_chain(
                certificate, private_key, password=lambda: env.get("MOCHI_TLS_KEY_PASSWORD", "")
            )
            context.set_alpn_protocols(["http/1.1"])
        except (OSError, ValueError):
            raise ValueError(
                "Cannot load the TLS certificate/key pair; check files and password"
            ) from None
        options.update(
            ssl_certfile=str(certificate),
            ssl_keyfile=str(private_key),
            ssl_context_factory=lambda config, default_factory: context,
        )
    return options
