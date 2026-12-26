"""Exercise the transport against a private-interface TLS peer."""

import base64
import datetime
import ipaddress
import json
import socket
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from app.integrations.connectors.http_transport import TransportError, execute


@pytest.fixture
def peer(tmp_path, monkeypatch):
    networks = [
        ipaddress.ip_network(n)
        for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ]
    addresses = socket.getaddrinfo(
        socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM
    )
    ip = next(
        (
            a[4][0]
            for a in addresses
            if any(ipaddress.ip_address(a[4][0]) in n for n in networks)
        ),
        None,
    )
    if not ip:
        pytest.skip("A private IPv4 interface is required")

    def make_cert(name, issuer=None, signer=None, usage=None):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
        now = datetime.datetime.now(datetime.timezone.utc)
        builder = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer.subject if issuer else subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(
                x509.BasicConstraints(ca=issuer is None, path_length=None),
                critical=True,
            )
        )
        if usage:
            builder = builder.add_extension(
                x509.ExtendedKeyUsage([usage]), critical=False
            )
        if usage == ExtendedKeyUsageOID.SERVER_AUTH:
            builder = builder.add_extension(
                x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]),
                critical=False,
            )
        cert = builder.sign(signer or key, hashes.SHA256())
        certfile = tmp_path / (name + ".pem")
        keyfile = tmp_path / (name + ".key")
        certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        keyfile.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        return cert, key, str(certfile), str(keyfile)

    ca, ca_key, ca_file, _ = make_cert("ca")
    _, _, server_cert, server_key = make_cert(
        "server", ca, ca_key, ExtendedKeyUsageOID.SERVER_AUTH
    )
    _, _, client_cert, client_key = make_cert(
        "client", ca, ca_key, ExtendedKeyUsageOID.CLIENT_AUTH
    )
    state = {"tokens": 0, "reject": False, "requests": 0}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, data):
            body = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            form = parse_qs(
                self.rfile.read(int(self.headers["Content-Length"])).decode()
            )
            if self.path != "/token" or form.get("grant_type") != [
                "client_credentials"
            ]:
                return self.reply(400, {})
            state["tokens"] += 1
            self.reply(
                200,
                {
                    "access_token": "token-" + form["client_secret"][0],
                    "expires_in": 120,
                    "token_type": "Bearer",
                },
            )

        def do_GET(self):
            state["requests"] += 1
            if state["reject"]:
                return self.reply(401, {})
            self.reply(
                200,
                {
                    "authorization": self.headers.get("Authorization"),
                    "api_key": self.headers.get("X-Api-Key"),
                    "client_cert": bool(self.connection.getpeercert()),
                },
            )

    server = ThreadingHTTPServer((ip, 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(server_cert, server_key)
    context.load_verify_locations(ca_file)
    context.verify_mode = ssl.CERT_OPTIONAL
    server.socket = context.wrap_socket(server.socket, server_side=True)
    monkeypatch.setenv("EB_HTTP_PORTS", str(server.server_port))
    monkeypatch.setenv("EB_HTTP_NETWORKS", str(ipaddress.ip_network(ip + "/32")))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield (
            {"origin": f"https://{ip}:{server.server_port}", "ca": ca_file},
            state,
            client_cert,
            client_key,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_private_tls_auth_and_rotation(peer):
    target, state, cert, key = peer
    op = {"method": "GET", "path": "/orders"}
    assert execute(dict(target, auth="basic"), "user:pass", op, {})[
        "authorization"
    ] == ("Basic " + base64.b64encode(b"user:pass").decode())
    assert (
        execute(dict(target, auth="api_key", header="X-Api-Key"), "key", op, {})[
            "api_key"
        ]
        == "key"
    )
    assert execute(dict(target, auth="mtls", cert=cert, key_file=key), "", op, {})[
        "client_cert"
    ]
    oauth = dict(target, auth="oauth2", token_path="/token", client_id="client")
    assert execute(oauth, "old", op, {})["authorization"] == "Bearer token-old"
    execute(oauth, "old", op, {})
    assert state["tokens"] == 1
    assert execute(oauth, "new", op, {})["authorization"] == "Bearer token-new"
    assert state["tokens"] == 2
    state["reject"] = True
    with pytest.raises(TransportError) as exc:
        execute(oauth, "new", op, {})
    assert exc.value.status == 403
    state["reject"] = False
    execute(oauth, "new", op, {})
    assert state["tokens"] == 3


def test_client_choice_and_read(peer, tmp_path, monkeypatch):
    from pathlib import Path
    from fastapi import HTTPException
    from app.integrations.connections import http_certificates as certificates
    from app.integrations.workflows import http_pipeline as pipeline

    target, state, cert, key = peer
    (tmp_path / "master").write_bytes(b"Z" * 32)
    monkeypatch.setenv("EB_CONNECTION_KEY", str(tmp_path / "master"))
    for label in ("ca", "client", "server"):
        (tmp_path / (label + ".crt")).write_bytes((tmp_path / (label + ".pem")).read_bytes())
    (tmp_path / "unpaired.crt").write_bytes(Path(cert).read_bytes())
    (tmp_path / "wrong.crt").write_bytes(Path(cert).read_bytes())
    (tmp_path / "wrong.key").write_bytes((tmp_path / "server.key").read_bytes())
    trust, clients = certificates.choices()
    assert trust == ["ca.crt"]
    assert [item["name"] for item in clients] == ["client.crt"]
    assert set(clients[0]) == {"name", "valid_until"}
    cfg = dict(target, auth="mtls", ca="ca.crt", **certificates.client_identity("client.crt"))
    row = dict(config=cfg, id="report", credential=pipeline.seal("report", ""))
    op = dict(method="GET", path="/orders")
    assert pipeline.request(row, op, {})["client_cert"]
    cfg["certificate_id"] = "retired"
    with pytest.raises(HTTPException) as e:
        pipeline.request(row, op, {})
    assert e.value.status_code == 403
    for bad in ("wrong.crt", "unpaired.crt", "server.crt", "ca.crt", "../client.crt"):
        with pytest.raises(HTTPException):
            certificates.client_identity(bad)
    assert state["requests"] == 1
