#!/usr/bin/env python3
"""Offline test of bin/mqtttls.py: certificate import, broker address and the
error classification of the connection test, against a local TLS socket.

    python3 tests/mqtttls_test.py

Needs cryptography and paho-mqtt (the plugin's venv has both).
"""

from __future__ import annotations

import datetime
import ipaddress
import json
import socket
import ssl
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
import mqtttls  # noqa: E402

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402


def self_signed(ip: str):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "broker")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]), False)
            .sign(key, hashes.SHA256()))
    return cert, key


def tls_server(cert_pem: Path, key_pem: Path):
    """Accepts TLS handshakes on 127.0.0.1; returns the port."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(cert_pem), str(key_pem))
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)

    def run():
        while True:
            conn, _ = srv.accept()
            try:
                ctx.wrap_socket(conn, server_side=True).close()
            except (ssl.SSLError, OSError):
                conn.close()

    threading.Thread(target=run, daemon=True).start()
    return srv.getsockname()[1]


def connect(port: int, ca: Path, host: str = "127.0.0.1") -> str:
    ctx = mqtttls.ssl_context(ca)
    try:
        with socket.create_connection(("127.0.0.1", port), 3) as s:
            ctx.wrap_socket(s, server_hostname=host).close()
        return "ok"
    except BaseException as exc:  # noqa: BLE001
        return mqtttls.classify(exc)


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    cert, key = self_signed("127.0.0.1")
    der = tmp / "upload.der"
    der.write_bytes(cert.public_bytes(serialization.Encoding.DER))
    keyfile = tmp / "key.pem"
    keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    dest = tmp / mqtttls.CA_NAME

    # DER upload becomes PEM; the IP of the certificate is suggested.
    res = mqtttls.import_ca(der, dest, "localhost")
    assert res["ok"] and res["suggested_host"] == "127.0.0.1", res
    assert dest.read_bytes().startswith(b"-----BEGIN CERTIFICATE-----")
    assert mqtttls.import_ca(der, dest, "127.0.0.1")["suggested_host"] == "127.0.0.1"
    info = mqtttls.ca_info(dest)
    assert info["present"] and info["certs"][0]["names"] == ["127.0.0.1"], info
    assert mqtttls.ca_info(tmp / "missing.pem") == {"ok": True, "present": False}

    junk = tmp / "junk.txt"
    junk.write_text("no certificate")
    assert mqtttls.import_ca(junk, tmp / "x.pem") == {"ok": False, "error": "not_a_certificate"}

    # Address and port: without TLS untouched, with TLS port + certificate host.
    broker = {"host": "localhost", "port": 1883}
    assert mqtttls.broker_target({}, broker, tmp / "config.json") == ("localhost", 1883, None)
    h, p, ctx = mqtttls.broker_target({"tls": True, "tls_host": "192.168.1.12"}, broker, tmp / "config.json")
    assert (h, p) == ("192.168.1.12", 8883) and ctx is not None
    h, p, _ = mqtttls.broker_target({"tls": True, "tls_port": 8884}, broker, tmp / "config.json")
    assert (h, p) == ("localhost", 8884)

    assert mqtttls.host_matches("192.168.1.12", "192.168.1.12")
    assert mqtttls.host_matches("a.example.org", "*.example.org")
    assert not mqtttls.host_matches("example.org", "*.example.org")

    # Real handshakes: right CA + right address, wrong address, unknown CA.
    port = tls_server(dest, keyfile)
    assert connect(port, dest) == "ok"
    assert connect(port, dest, "localhost") == "cert_name"
    other, _ = self_signed("127.0.0.1")
    other_pem = tmp / "other.pem"
    other_pem.write_bytes(other.public_bytes(serialization.Encoding.PEM))
    assert connect(port, other_pem) == "cert_unknown"
    assert mqtttls.classify(ConnectionRefusedError()) == "refused"

    # The CLI prints a single JSON object.
    out = mqtttls.main(["ca-info", str(dest)])
    assert out == 0
    print(json.dumps({"ok": True}))
    print("mqtttls_test: all passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
