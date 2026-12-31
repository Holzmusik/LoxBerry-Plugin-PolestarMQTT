#!/usr/bin/env python3
"""MQTT over TLS for the Polestar bridge.

Used by polestar_bridge.py (ssl context, broker address) and, from the web
interface, as a small command line tool run with the plugin's venv Python:

  mqtttls.py ca-import <upload> <dest.pem> [host]   check and store a CA
  mqtttls.py ca-info <dest.pem>                     describe the stored CA
  mqtttls.py mqtt-test <config.json> <tls 0|1> <port> [host]

Every command prints one JSON object. The certificate is ALWAYS verified
(no "insecure" switch) and TLS 1.2 is the minimum. The MQTT credentials come
from the environment (POLESTARMQTT_MQTT_*), as for the bridge itself, never
from the command line.
"""

from __future__ import annotations

import ipaddress
import json
import os
import socket
import ssl
import sys
import tempfile
import threading
from pathlib import Path

CA_NAME = "mqtt-ca.pem"
MAX_CA_BYTES = 256 * 1024
DEFAULT_TLS_PORT = 8883


# ------------------------------------------------------------ certificates --

def parse_certificates(data: bytes) -> list:
    from cryptography import x509
    if b"-----BEGIN" in data:
        certs = x509.load_pem_x509_certificates(data)
    else:
        certs = [x509.load_der_x509_certificate(data)]
    if not certs:
        raise ValueError("no certificate")
    return certs


def certificate_names(cert) -> list[str]:
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    names: list[str] = []
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        names += [str(n) for n in san.get_values_for_type(x509.IPAddress)]
        names += san.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        pass
    if not names:
        names += [a.value for a in cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
    return names


def is_ca(cert) -> bool:
    from cryptography import x509
    try:
        return bool(cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
    except x509.ExtensionNotFound:
        return False


def describe(cert) -> dict:
    from cryptography.x509.oid import NameOID
    cn = [a.value for a in cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
    return {
        "subject": cn[0] if cn else cert.subject.rfc4514_string(),
        "names": certificate_names(cert),
        "ca": is_ca(cert),
        "not_after": cert.not_valid_after_utc.strftime("%Y-%m-%d"),
    }


def host_matches(host: str, name: str) -> bool:
    host, name = host.strip().lower(), name.strip().lower()
    if not host or not name:
        return False
    try:
        return ipaddress.ip_address(host) == ipaddress.ip_address(name)
    except ValueError:
        pass
    if name.startswith("*."):
        return "." in host and host.split(".", 1)[1] == name[2:]
    return host == name


def suggest_host(certs: list, host: str) -> str:
    """The address to connect to: the current one if the certificate names it,
    otherwise the first name of a server certificate in the upload. An upload
    of only a CA certificate gives no suggestion."""
    names = [n for c in certs for n in certificate_names(c)]
    if host and any(host_matches(host, n) for n in names):
        return host
    for c in certs:
        if not is_ca(c) or len(certs) == 1:
            for n in certificate_names(c):
                if not n.startswith("*."):
                    return n
    return ""


def import_ca(src: Path, dest: Path, host: str = "") -> dict:
    data = src.read_bytes()
    if len(data) > MAX_CA_BYTES:
        return {"ok": False, "error": "too_large"}
    try:
        certs = parse_certificates(data)
    except Exception:  # noqa: BLE001 - any parse error means "not a certificate"
        return {"ok": False, "error": "not_a_certificate"}
    from cryptography.hazmat.primitives.serialization import Encoding
    pem = b"".join(c.public_bytes(Encoding.PEM) for c in certs)
    fd, tmp = tempfile.mkstemp(prefix=".mqtt-ca.", dir=str(dest.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            os.fchmod(fh.fileno(), 0o600)
            fh.write(pem)
        os.replace(tmp, dest)
    except OSError:
        with_suppress_unlink(tmp)
        raise
    return {"ok": True, "certs": [describe(c) for c in certs], "suggested_host": suggest_host(certs, host)}


def with_suppress_unlink(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def ca_info(dest: Path) -> dict:
    if not dest.is_file():
        return {"ok": True, "present": False}
    try:
        certs = parse_certificates(dest.read_bytes())
    except Exception:  # noqa: BLE001
        return {"ok": True, "present": True, "error": "not_a_certificate", "certs": []}
    return {"ok": True, "present": True, "certs": [describe(c) for c in certs]}


# -------------------------------------------------------------- connection --

def ca_file(config_path: Path) -> Path:
    return Path(config_path).parent / CA_NAME


def ssl_context(ca: Path | None) -> ssl.SSLContext:
    # With a cafile, create_default_context trusts ONLY that file; without, the
    # system CAs (for a broker with a public certificate).
    ctx = ssl.create_default_context(cafile=str(ca) if ca and ca.is_file() else None)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def broker_target(mqtt_cfg: dict, broker: dict, config_path: Path) -> tuple[str, int, ssl.SSLContext | None]:
    """Host, port and TLS context for the broker LoxBerry reported. With TLS
    the port is the TLS port, and the host the address the certificate is
    issued to (paho checks the certificate against the host it connects to)."""
    if not mqtt_cfg.get("tls"):
        return broker["host"], int(broker["port"]), None
    host = (mqtt_cfg.get("tls_host") or "").strip() or broker["host"]
    port = int(mqtt_cfg.get("tls_port") or DEFAULT_TLS_PORT)
    return host, port, ssl_context(ca_file(config_path))


def classify(exc: BaseException) -> str:
    if isinstance(exc, ssl.SSLCertVerificationError):
        msg = (exc.verify_message or str(exc)).lower()
        if "hostname" in msg or "ip address mismatch" in msg:
            return "cert_name"
        if "expired" in msg:
            return "cert_expired"
        return "cert_unknown"
    if isinstance(exc, ssl.SSLError):
        return "tls"
    if isinstance(exc, ConnectionRefusedError):
        return "refused"
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return "timeout"
    if isinstance(exc, socket.gaierror):
        return "dns"
    if isinstance(exc, OSError):
        return "network"
    return "other"


def mqtt_test(config_path: Path, tls: bool, port: int, host: str) -> dict:
    import paho.mqtt.client as mqtt
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import polestar_bridge as pb

    cfg = json.loads(Path(config_path).read_text())
    m = dict(cfg.get("mqtt") or {})
    m.update({"tls": tls, "tls_port": port, "tls_host": host})
    broker = pb.resolve_broker({"mqtt": m})
    target_host, target_port, ctx = broker_target(m, broker, config_path)
    result = {"host": target_host, "port": target_port, "tls": ctx is not None}

    pw = broker["password"]
    try:
        pw = pb.decrypt(Path(config_path), pw)
    except Exception:  # noqa: BLE001
        pass
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="polestarmqtt-test-%d" % os.getpid())
    if broker["username"]:
        c.username_pw_set(broker["username"], pw)
    if ctx:
        c.tls_set_context(ctx)
    done = threading.Event()
    outcome: dict = {}

    def on_connect(_c, _u, _f, rc, _p=None):
        outcome["rc"] = rc
        done.set()

    c.on_connect = on_connect
    try:
        c.connect(target_host, target_port, 10)
    except BaseException as exc:  # noqa: BLE001
        return {**result, "ok": False, "kind": classify(exc), "detail": str(exc)[:300]}
    c.loop_start()
    try:
        if not done.wait(8):
            return {**result, "ok": False, "kind": "timeout", "detail": ""}
        rc = outcome["rc"]
        if getattr(rc, "is_failure", False):
            return {**result, "ok": False, "kind": "auth", "detail": str(rc)}
        return {**result, "ok": True}
    finally:
        c.disconnect()
        c.loop_stop()


# --------------------------------------------------------------------- CLI --

def main(argv: list[str]) -> int:
    try:
        if len(argv) >= 3 and argv[0] == "ca-import":
            out = import_ca(Path(argv[1]), Path(argv[2]), argv[3] if len(argv) > 3 else "")
        elif len(argv) == 2 and argv[0] == "ca-info":
            out = ca_info(Path(argv[1]))
        elif len(argv) >= 4 and argv[0] == "mqtt-test":
            out = mqtt_test(Path(argv[1]), argv[2] == "1", int(argv[3]), argv[4] if len(argv) > 4 else "")
        else:
            print(json.dumps({"ok": False, "error": "usage"}))
            return 2
    except Exception as exc:  # noqa: BLE001
        out = {"ok": False, "error": "failed", "detail": str(exc)[:300]}
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
