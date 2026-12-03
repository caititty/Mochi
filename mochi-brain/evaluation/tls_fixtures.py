"""Temporary test PKI using the existing OpenSSL executable; never installs trust."""

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Certificates:
    ca: Path
    cert: Path
    key: Path


def make_certificates(directory: Path, password=None):
    executable = shutil.which("openssl")
    if not executable:
        raise RuntimeError("TLS evaluation requires an existing openssl executable")
    directory.mkdir(parents=True, exist_ok=True)
    root_key, ca = directory / "ca.key", directory / "ca.pem"
    key, csr, cert = directory / "server.key", directory / "server.csr", directory / "server.pem"
    env = {**os.environ, **({"MOCHI_TEST_TLS_PASSWORD": password} if password is not None else {})}

    def run(arguments):
        try:
            subprocess.run(
                [executable, *map(str, arguments)],
                check=True,
                timeout=15,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError):
            raise RuntimeError("Cannot generate temporary TLS evaluation certificates") from None

    run(
        [
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-sha256",
            "-days",
            "2",
            "-subj",
            "/CN=Mochi temporary test CA",
            "-addext",
            "basicConstraints=critical,CA:TRUE",
            "-addext",
            "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout",
            root_key,
            "-out",
            ca,
        ]
    )
    run(
        [
            "req",
            "-new",
            "-newkey",
            "rsa:2048",
            "-sha256",
            "-subj",
            "/CN=localhost",
            "-keyout",
            key,
            "-out",
            csr,
            *(["-nodes"] if password is None else ["-passout", "env:MOCHI_TEST_TLS_PASSWORD"]),
        ]
    )
    extensions = directory / "server.ext"
    extensions.write_text(
        "basicConstraints=critical,CA:FALSE\n"
        "keyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n"
        "subjectAltName=IP:127.0.0.1,DNS:localhost\n"
        "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n"
    )
    run(
        [
            "x509",
            "-req",
            "-in",
            csr,
            "-CA",
            ca,
            "-CAkey",
            root_key,
            "-CAcreateserial",
            "-out",
            cert,
            "-days",
            "2",
            "-sha256",
            "-extfile",
            extensions,
        ]
    )
    root_key.chmod(0o600)
    key.chmod(0o600)
    return Certificates(ca, cert, key)
