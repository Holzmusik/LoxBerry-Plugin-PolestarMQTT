#!/usr/bin/env python3
"""Diagnostic: which Polestar backend queries offer vehicle/order images?

Read-only. Run ONCE on the LoxBerry, as user loxberry, with the plugin's venv:

    /opt/loxberry/data/plugins/polestarmqtt/venv/bin/python probe_vehicle_images.py

What it does:
  1. logs in with the Polestar ID stored in the plugin config (its own session;
     the bridge's token.json is not touched)
  2. asks the app backend which GraphQL queries exist (introspection) and shows
     the ones about cars, orders, deliveries and images, with their fields
  3. tries known "studio image" fields on the app backend and on the older
     my-star endpoint

Nothing is changed in the account or on the car. The output masks VINs and the
e-mail address and never contains password or token. Image URLs are printed in
full - they are what we are looking for.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

LBHOME = Path(os.environ.get("LBHOMEDIR", "/opt/loxberry"))
PLUGIN = os.environ.get("POLESTAR_PLUGIN", "polestarmqtt")
CONFIG = LBHOME / "config/plugins" / PLUGIN / "config.json"
BRIDGE = LBHOME / "bin/plugins" / PLUGIN / "polestar_bridge.py"

APP_URL = "https://pc-api.polestar.com/eu-north-1/app-backend/api/graphql"
MYSTAR_URL = "https://pc-api.polestar.com/eu-north-1/my-star/"
INTERESTING = re.compile(r"car|vehicle|order|deliver|image|garage|content|consumer|vdms", re.I)
VIN = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")

SECRETS: list[str] = []


def mask(text: str) -> str:
    text = VIN.sub(lambda m: "VIN..." + m.group(0)[-4:], str(text))
    for s in SECRETS:
        if s:
            text = text.replace(s, "<email>")
    return text


def show(title: str) -> None:
    print("\n=== " + title)


def walk(obj, path: str = "", depth: int = 0, out: list | None = None) -> list:
    """Flatten a JSON result into 'path = value' lines."""
    out = [] if out is None else out
    if depth > 12 or len(out) > 400:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            walk(v, f"{path}.{k}" if path else k, depth + 1, out)
    elif isinstance(obj, list):
        if not obj:
            out.append(f"{path} = []")
        for i, v in enumerate(obj[:6]):
            walk(v, f"{path}[{i}]", depth + 1, out)
    else:
        v = str(obj)
        out.append(f"{path} = {v if len(v) < 300 or 'http' in v else v[:300] + '...'}")
    return out


def errors_text(data: dict) -> str:
    errs = data.get("errors") or []
    return " | ".join(str(e.get("message", e))[:300] for e in errs if isinstance(e, dict)) or str(errs)[:300]


async def gql(client, url: str, headers: dict, query: str, op: str | None = None) -> dict:
    body = {"query": query, "variables": {}}
    if op:
        body["operationName"] = op
    r = await client.post(url, headers=headers, json=body)
    try:
        data = r.json()
    except ValueError:
        return {"_http": r.status_code, "_text": r.text[:300]}
    if isinstance(data, dict):
        data["_http"] = r.status_code
        return data
    return {"_http": r.status_code, "_raw": data}


def report(name: str, res: dict) -> None:
    show(name)
    print(f"HTTP {res.get('_http')}")
    if res.get("errors"):
        print("Fehler:", mask(errors_text(res)))
    if res.get("data") is not None:
        lines = walk(res["data"])
        print("\n".join(mask(l) for l in lines) or "(leer)")
    for k in ("_text", "_raw"):
        if k in res:
            print(mask(str(res[k])[:300]))


TYPE_REF = "kind name ofType { kind name ofType { kind name ofType { kind name } } }"


def type_name(t: dict | None) -> str:
    while t and not t.get("name"):
        t = t.get("ofType")
    return (t or {}).get("name") or "?"


async def introspect(client, headers: dict) -> None:
    res = await gql(client, APP_URL, headers,
                    "query Introspect { __schema { queryType { fields { name args { name } type { %s } } } } }" % TYPE_REF,
                    "Introspect")
    show("1. Introspection: Abfragen im app-backend")
    if res.get("errors") or not res.get("data"):
        print(f"HTTP {res.get('_http')} - Introspection nicht moeglich:", mask(errors_text(res)) if res.get("errors") else "")
        return
    fields = res["data"]["__schema"]["queryType"]["fields"] or []
    print(f"{len(fields)} Abfragen insgesamt:", ", ".join(sorted(f["name"] for f in fields)))
    seen: set[str] = set()
    todo = [(f["name"], type_name(f["type"])) for f in fields if INTERESTING.search(f["name"])]
    # Also follow the types of namespace fields like "vdms".
    for qname, tname in todo[:25]:
        await describe(client, headers, f"{qname} -> {tname}", tname, seen, depth=0)


async def describe(client, headers: dict, label: str, tname: str, seen: set, depth: int) -> None:
    if tname in seen or tname in ("String", "Int", "Boolean", "Float", "ID", "?") or depth > 3:
        return
    seen.add(tname)
    res = await gql(client, APP_URL, headers,
                    'query T { __type(name: "%s") { name kind fields { name type { %s } } } }' % (tname, TYPE_REF), "T")
    t = (res.get("data") or {}).get("__type")
    if not t or not t.get("fields"):
        return
    names = [(f["name"], type_name(f["type"])) for f in t["fields"]]
    print(f"\n  {'  ' * depth}{label}: " + ", ".join(f"{n}:{tn}" for n, tn in names))
    for n, tn in names:
        if INTERESTING.search(n) or INTERESTING.search(tn) or re.search(r"model|studio|url|exterior", n, re.I):
            await describe(client, headers, f"{n} -> {tn}", tn, seen, depth + 1)


GUESSES = [
    ("2a. app-backend: vdms + content.images.studio", APP_URL, "app", """
query GetVDMSCars { vdms { getVehiclesInformation {
  vin modelYear content { model { code name } images { studio { url angles resolutions } } }
} } }""", "GetVDMSCars"),
    ("2b. app-backend: getConsumerCarsV2 + images", APP_URL, "app", """
query GetConsumerCarsV2 { getConsumerCarsV2 {
  vin modelYear content { model { code name } exterior { code name } images { studio { url angles resolutions } } }
} }""", "GetConsumerCarsV2"),
    ("2c. my-star (alte Schnittstelle): getConsumerCarsV2 + images", MYSTAR_URL, "bearer", """
query getCars { getConsumerCarsV2 {
  vin internalVehicleIdentifier modelYear
  content { model { code name } exterior { code name } wheels { code name } images { studio { url angles resolutions } } }
} }""", "getCars"),
]


async def main() -> int:
    sys.path.insert(0, str(BRIDGE.parent))
    spec = importlib.util.spec_from_file_location("polestar_bridge", BRIDGE)
    pb = importlib.util.module_from_spec(spec)
    sys.modules["polestar_bridge"] = pb
    spec.loader.exec_module(pb)

    cfg = pb.load_config(CONFIG)
    email = cfg["polestar"]["email"]
    password = pb.decrypt(CONFIG, cfg["polestar"]["password"])
    if not email or not password:
        print("Keine Polestar ID in der Plugin-Konfiguration.")
        return 1
    SECRETS.append(email)

    import httpx
    from importlib.metadata import version
    from polestar_api.auth import AuthManager, MemoryTokenStore
    try:
        from polestar_api.discovery import _app_backend_headers as app_headers
    except ImportError:  # other library version
        def app_headers(token):
            return {"X-PolestarId-Authorization": f"Bearer {token}"}

    print("unofficial-polestar-api", version("unofficial-polestar-api"))
    auth = AuthManager(token_store=MemoryTokenStore())
    await auth.authenticate(email, password)
    token = await auth.ensure_valid_token()
    print("Anmeldung ok.")

    headers_app = {**app_headers(token), "Content-Type": "application/json",
                   "Accept": "application/graphql-response+json, application/json"}
    headers_bearer = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    async with httpx.AsyncClient(timeout=30) as client:
        try:
            await introspect(client, headers_app)
        except Exception as exc:  # noqa: BLE001
            print("Introspection fehlgeschlagen:", type(exc).__name__, mask(str(exc))[:300])
        for title, url, kind, query, op in GUESSES:
            try:
                res = await gql(client, url, headers_app if kind == "app" else headers_bearer, query, op)
                report(title, res)
            except Exception as exc:  # noqa: BLE001
                show(title)
                print("fehlgeschlagen:", type(exc).__name__, mask(str(exc))[:300])
    print("\nFertig. Bitte die komplette Ausgabe schicken.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
