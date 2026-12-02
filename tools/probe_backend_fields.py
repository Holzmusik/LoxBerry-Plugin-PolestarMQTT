#!/usr/bin/env python3
"""Diagnostic: find order / image fields in the Polestar app backend.

Read-only. Run ONCE on the LoxBerry, as user loxberry, with the plugin's venv:

    /opt/loxberry/data/plugins/polestarmqtt/venv/bin/python probe_backend_fields.py

The app backend has introspection switched off, but its validator reports every
unknown field of a query at once. So the script sends batches of candidate
field names and keeps the ones NOT reported as unknown; for object fields the
error message usually names the type, and the script descends into it. At the
end it really queries the scalar fields it found (e.g. image URLs, order data).

Nothing is changed in the account or on the car. VINs and the e-mail address
are masked, password and token are never printed.
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import re
import sys
from pathlib import Path

LBHOME = Path(os.environ.get("LBHOMEDIR", "/opt/loxberry"))
PLUGIN = os.environ.get("POLESTAR_PLUGIN", "polestarmqtt")
CONFIG = LBHOME / "config/plugins" / PLUGIN / "config.json"
BRIDGE = LBHOME / "bin/plugins" / PLUGIN / "polestar_bridge.py"
APP_URL = "https://pc-api.polestar.com/eu-north-1/app-backend/api/graphql"

MAX_REQUESTS = 90
BATCH = 45
MAX_DEPTH = 4

CANDIDATES = """
id vin name code title type status state label description value text key
model modelName modelYear modelCode year variant edition trim version package packages
image images imageUrl imageUrls studio studioImage studioImages studioUrl media pictures picture
photo photos render renders renderUrl renderImages visualization visualisation thumbnail thumbnailUrl
hero heroImage url urls src angles resolutions angle resolution size format
exterior exteriorImage exteriorImages interior interiorImage colour color colors paint wheels rims
motor powertrain battery
content specification specifications config configuration carConfiguration features options equipment
order orders myOrders getOrders getOrder getMyOrders orderList orderOverview getOrderOverview
orderDetails orderStatus orderNumber orderId orderLines consumerOrders getConsumerOrders carOrders
getCarOrders ordersV2 getOrdersV2 purchase purchases
delivery deliveries getDeliveries deliveryDate deliveryStatus estimatedDelivery handover deliveryInfo
car cars getCars myCars getMyCars garage getGarage myGarage vehicle vehicles getVehicles myVehicles
getVehicle getVehiclesInformation vehicleInformation carImages getCarImages vehicleImages
consumer getConsumer me getMe user getUser profile getProfile account customer getCustomer
registrationNo internalVehicleIdentifier pno pno34 pno12 market locale vdms
""".split()

# Descend only into object fields that look relevant.
RELEVANT = re.compile(r"order|car|vehicle|deliver|garage|consumer|user|me$|profile|image|studio|media|"
                      r"render|picture|photo|visual|content|model|exterior|config|vdms|purchase|hero|thumb", re.I)
VIN = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")
SECRETS: list[str] = []
QUOTED = r"['\"`]"


def mask(text) -> str:
    text = VIN.sub(lambda m: "VIN..." + m.group(0)[-4:], str(text))
    for s in SECRETS:
        if s:
            text = text.replace(s, "<email>")
    return text


class Prober:
    def __init__(self, client, headers):
        self.client = client
        self.headers = headers
        self.requests = 0
        # path tuple -> {field: ("scalar"|"object"|"args"|"?", detail)}
        self.found: dict[tuple, dict] = {}
        # path tuple -> GraphQL type name of the object at that path
        self.types: dict[tuple, str] = {}

    async def post(self, query: str) -> dict:
        self.requests += 1
        r = await self.client.post(APP_URL, headers=self.headers, json={"query": query, "variables": {}})
        try:
            data = r.json()
        except ValueError:
            return {"_http": r.status_code, "errors": [{"message": r.text[:300]}]}
        return data if isinstance(data, dict) else {"errors": [{"message": str(data)[:300]}]}

    def learn_root_type(self, data: dict) -> None:
        msg = " | ".join(str(e.get("message")) for e in data.get("errors") or [])
        print("Validator-Test:", mask(msg)[:300])
        tm = re.search(r"on type " + QUOTED + r"(\w+)" + QUOTED, msg)
        if tm:
            self.types[()] = tm.group(1)

    @staticmethod
    def wrap(path: tuple, inner: str) -> str:
        q = inner
        for p in reversed(path):
            q = f"{p} {{ {q} }}"
        return "query P { " + q + " }"

    async def probe(self, path: tuple) -> dict:
        result: dict[str, tuple[str, str]] = {}
        for i in range(0, len(CANDIDATES), BATCH):
            if self.requests >= MAX_REQUESTS:
                break
            names = CANDIDATES[i:i + BATCH]
            data = await self.post(self.wrap(path, " ".join(names)))
            msgs = [str(e.get("message", e)) for e in (data.get("errors") or []) if isinstance(e, dict)]
            # The parent itself invalid on ITS parent type? Then nothing below is
            # validated and every candidate would wrongly look like it exists.
            # (Compare the type: the same name may legitimately be unknown deeper down.)
            gp_type = self.types.get(path[:-1]) if path else None
            if path and gp_type and any(
                    re.search(f"Cannot query field {QUOTED}{re.escape(path[-1])}{QUOTED} on type {QUOTED}"
                              f"{re.escape(gp_type)}{QUOTED}", m) for m in msgs):
                return {}
            if not msgs:
                continue  # no validation errors at all for this batch: cannot judge it
            for n in names:
                mine = [m for m in msgs if re.search(f"{QUOTED}{re.escape(n)}{QUOTED}", m)]
                if any(re.search(r"Cannot query field|is undefined|does not exist|Unknown field", m, re.I) for m in mine):
                    continue
                if not mine:
                    result[n] = ("scalar", "")
                elif any(re.search(r"argument", m, re.I) for m in mine):
                    result[n] = ("args", " | ".join(mine)[:300])
                else:
                    tm = re.search(r"type " + QUOTED + r"([\w\[\]!]+)" + QUOTED, " ".join(mine))
                    result[n] = ("object", tm.group(1) if tm else " | ".join(mine)[:200])
                    if tm:
                        self.types[path + (n,)] = tm.group(1).strip("[]!")
        self.found[path] = result
        return result

    async def explore(self, path: tuple = (), depth: int = 0) -> None:
        res = await self.probe(path)
        label = " > ".join(path) or "(Wurzel)"
        if not res:
            print(f"\n[{label}] nichts gefunden")
            return
        print(f"\n[{label}]")
        for n, (kind, detail) in sorted(res.items()):
            print(f"  {n:28} {kind:7} {mask(detail)}")
        if depth >= MAX_DEPTH:
            return
        for n, (kind, detail) in sorted(res.items()):
            if kind == "object" and (RELEVANT.search(n) or RELEVANT.search(detail)) and self.requests < MAX_REQUESTS:
                await self.explore(path + (n,), depth + 1)

    async def fetch_values(self) -> None:
        print("\n=== Echte Werte der gefundenen Felder")
        for path, res in self.found.items():
            scalars = [n for n, (k, _) in res.items() if k == "scalar"]
            if not path or not scalars or self.requests >= MAX_REQUESTS:
                continue
            data = await self.post(self.wrap(path, " ".join(scalars)))
            print(f"\n[{' > '.join(path)}]")
            if data.get("errors"):
                print("  Fehler:", mask(" | ".join(str(e.get('message', e)) for e in data["errors"]))[:400])
            for line in walk(data.get("data")):
                print("  " + mask(line))


def walk(obj, path: str = "", out: list | None = None) -> list:
    out = [] if out is None else out
    if len(out) > 200:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            walk(v, f"{path}.{k}" if path else k, out)
    elif isinstance(obj, list):
        if not obj:
            out.append(f"{path} = []")
        for i, v in enumerate(obj[:5]):
            walk(v, f"{path}[{i}]", out)
    elif obj is not None:
        v = str(obj)
        out.append(f"{path} = {v if len(v) < 300 or 'http' in v else v[:300] + '...'}")
    return out


async def main() -> int:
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
    from polestar_api.auth import AuthManager, MemoryTokenStore
    from polestar_api.discovery import _app_backend_headers

    auth = AuthManager(token_store=MemoryTokenStore())
    await auth.authenticate(email, password)
    token = await auth.ensure_valid_token()
    print("Anmeldung ok.")
    headers = {**_app_backend_headers(token), "Content-Type": "application/json",
               "Accept": "application/graphql-response+json, application/json"}

    async with httpx.AsyncClient(timeout=30) as client:
        p = Prober(client, headers)
        # Sanity check: does the validator answer the way the script expects?
        p.learn_root_type(await p.post("query P { thisFieldDoesNotExist123 }"))
        await p.explore(())
        if ("vdms",) not in p.found:
            await p.explore(("vdms",), 1)
        await p.fetch_values()
        print(f"\n{p.requests} Anfragen. Fertig - bitte die komplette Ausgabe schicken.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
