"""Validate bind/TLS admission and the exact SSLContext given to Uvicorn."""

import json
import ssl
from argparse import Namespace

import httpx
import pytest
from uvicorn import Config

from app.owner.client import run_owner
from app.transport import client_context, server_options
from evaluation.tls_fixtures import make_certificates


@pytest.fixture(scope="module")
def certificates(tmp_path_factory):
    return make_certificates(tmp_path_factory.mktemp("tls-pki"))


@pytest.fixture(scope="module")
def encrypted(tmp_path_factory):
    return make_certificates(
        tmp_path_factory.mktemp("tls-encrypted"), password="fixture-password-only"
    )


def test_default_loopback_and_proxy_headers_policy():
    assert server_options() == {"host": "127.0.0.1", "port": 8000, "proxy_headers": False}
    assert server_options("localhost")["host"] == "127.0.0.1"
    assert server_options("::1")["host"] == "::1"


@pytest.mark.parametrize("host", ["0.0.0.0", "192.0.2.10", "::", "2001:db8::1"])
def test_non_loopback_cannot_serve_plaintext(host):
    with pytest.raises(ValueError, match="require.*TLS"):
        server_options(host)


@pytest.mark.parametrize(
    "host", ["example.com", "http://127.0.0.1", "127.0.0.1:8000", "127.0.0.1\n"]
)
def test_ambiguous_bind_addresses_are_rejected(host):
    with pytest.raises(ValueError):
        server_options(host)


@pytest.mark.parametrize("port", [0, -1, 65536, True])
def test_invalid_ports_fail_before_binding(port):
    with pytest.raises(ValueError):
        server_options(port=port)


@pytest.mark.parametrize(
    "arguments",
    [{"cert": "absent.pem"}, {"key": "absent.key"}, {"cert": "absent.pem", "key": "absent.key"}],
)
def test_incomplete_or_missing_credentials_never_fall_back(arguments):
    with pytest.raises(ValueError):
        server_options(**arguments)


def test_real_uvicorn_config_receives_prevalidated_context(certificates, monkeypatch, tmp_path):
    keylog = tmp_path / "should-not-exist.log"
    monkeypatch.setenv("SSLKEYLOGFILE", str(keylog))
    options = server_options("0.0.0.0", 8443, cert=certificates.cert, key=certificates.key)

    async def app(scope, receive, send):
        pass

    config = Config(app, **options, log_config=None)
    config.load()
    assert config.ssl.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert config.ssl.keylog_filename is None and config.proxy_headers is False
    client = client_context(certificates.ca)
    assert client.check_hostname and client.verify_mode == ssl.CERT_REQUIRED
    assert client.minimum_version >= ssl.TLSVersion.TLSv1_2 and not keylog.exists()


def test_encrypted_key_uses_only_explicit_environment(encrypted):
    for password in ("", "wrong"):
        with pytest.raises(ValueError) as error:
            server_options(
                cert=encrypted.cert, key=encrypted.key, environ={"MOCHI_TLS_KEY_PASSWORD": password}
            )
        assert "fixture-password-only" not in str(error.value)
    options = server_options(
        cert=encrypted.cert,
        key=encrypted.key,
        environ={"MOCHI_TLS_KEY_PASSWORD": "fixture-password-only"},
    )
    context = options["ssl_context_factory"](None, None)
    assert isinstance(context, ssl.SSLContext)
    assert "fixture-password-only" not in repr(options)


def test_mismatched_certificate_key_pair_fails(certificates, encrypted):
    with pytest.raises(ValueError):
        server_options(
            cert=certificates.cert,
            key=encrypted.key,
            environ={"MOCHI_TLS_KEY_PASSWORD": "fixture-password-only"},
        )


def test_invalid_client_ca_file_is_fixed_error(tmp_path):
    ca = tmp_path / "invalid.pem"
    ca.write_text("private-fixture-data")
    with pytest.raises(ValueError) as error:
        client_context(ca)
    assert "private-fixture-data" not in str(error.value)


@pytest.mark.parametrize("https,custom_ca", [(True, False), (False, True)])
async def test_owner_https_preserves_certificate_and_hostname_checks(
    tmp_path, monkeypatch, certificates, https, custom_ca
):
    identity = "body:tls-fixture"
    key = "owner-tls-fixture-independent-key-123456789"
    monkeypatch.setenv("MOCHI_OWNER_KEYS", json.dumps({identity: key}))
    payload = tmp_path / "list.json"
    payload.write_text('{"op":"memory_list"}')
    calls = []
    real_client = httpx.AsyncClient

    def create(**options):
        context = options["verify"]
        assert isinstance(context, ssl.SSLContext)
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        assert options["follow_redirects"] is False and options["trust_env"] is False
        return real_client(transport=httpx.MockTransport(lambda req: record(req)), **options)

    def record(req):
        calls.append(req)
        return httpx.Response(200, json={"device_id": identity, "data": {"items": []}})

    monkeypatch.setattr("app.owner.client.httpx.AsyncClient", create)
    args = Namespace(
        device_id=identity,
        port=8443,
        request=payload,
        file=None,
        expected_version=None,
        https=https,
        tls_ca=certificates.ca if custom_ca else None,
    )
    await run_owner(args)
    assert calls[0].url.scheme == "https" and calls[0].url.host == "127.0.0.1"


@pytest.mark.parametrize("path", ["/api/device-session", "/api/library/import"])
async def test_remote_request_cannot_gain_local_access_with_spoofed_host(tmp_path, path):
    from app.config import Settings
    from app.main import create_app

    app = create_app(Settings(data_dir=tmp_path))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("192.0.2.1", 12345)),
            base_url="https://127.0.0.1:8000",
        ) as client:
            response = await client.post(
                path,
                json={"device_id": "virtual-device"},
                headers={"Origin": "https://127.0.0.1:8000", "X-Forwarded-For": "127.0.0.1"},
            )
            assert response.status_code == 403


async def test_remote_virtual_socket_is_rejected_even_with_local_host_and_ticket(tmp_path):
    from test_websocket import Socket, get_ticket

    from app.config import Settings
    from app.main import create_app

    app = create_app(Settings(data_dir=tmp_path))
    async with app.router.lifespan_context(app):
        socket = Socket(app)
        socket.ticket = (await get_ticket(app)).json()
        assert (await socket.open(peer="192.0.2.1"))["type"] == "websocket.close"
        await socket.task
        assert not app.state.hub.sessions
