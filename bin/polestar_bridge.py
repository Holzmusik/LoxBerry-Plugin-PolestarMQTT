#!/usr/bin/env python3
"""Polestar <-> MQTT bridge (LoxBerry plugin "polestarmqtt").

Pure protocol bridge: no decision logic. Loxone decides, the bridge reacts to
what is published on MQTT. Every vehicle has its own level <id> (car1, ... or
the name set on the Settings tab), also when there is only one:

    <prefix><id>/set/mode   away | home | charging   (or 0 | 1 | 2)
    <prefix>set/mode        the same for all vehicles
    <prefix><id>/cmd/<name> lock unlock climate_start climate_stop target_soc
                            amp_limit honk_flash charge_now charge_stop refresh
                            (retained command messages are ignored)
    <prefix>cmd/<name>      only while exactly one vehicle is online
    (state is published below <prefix><id>/, e.g. <prefix>car1/battery/charge_level;
     account level: <prefix>status, state, error, vehicles, info/lib_version)

Modes control how aggressively the car is queried:
    away      streams (battery, exterior, location) + backup poll every away_s
    home      no streams, poll every home_s
    charging  no streams, poll battery+availability every charging_s

Uses the unofficial Polestar API (reverse engineered, may break any time).

Usage:
    polestar_bridge.py run [--demo] [--print]
    polestar_bridge.py encrypt|decrypt          # stdin -> stdout, uses secret.key next to config
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import contextlib
import dataclasses
import enum
import json
import logging
import os
import re
import signal
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("polestarmqtt")

LBHOME = Path(os.environ.get("LBHOMEDIR", "/opt/loxberry"))
DEFAULT_CONFIG_PATH = LBHOME / "config/plugins/polestarmqtt/config.json"

DEFAULT_CONFIG = {
    "polestar": {"email": "", "password": "", "allow_commands": False, "allow_unlock": False,
                 "allow_charge": False},
    # One entry per vehicle the user wants to name or give a picture. Empty =
    # every vehicle of the account, as car1, car2, ... (see assign_vehicles).
    "vehicles": [],
    "mqtt": {"use_local_broker": True, "host": "", "port": 1883, "username": "", "password": "",
             "topic_prefix": "polestar/", "client_id": "polestarmqtt",
             # TLS: port 8883 and the address the broker certificate is issued
             # to; the CA uploaded in the web interface is config/mqtt-ca.pem.
             "tls": False, "tls_port": 8883, "tls_host": ""},
    "polling": {"home_s": 1800, "away_s": 900, "charging_s": 300, "full_refresh_s": 3600},
    "default_mode": "away",
}

MODES = ("away", "home", "charging")

# Vehicles. Every vehicle has its own topic level <prefix><id>/..., also when
# there is only one, so a second car never changes the topics of the first.
MAX_VEHICLES = 5
VEHICLE_ID_RE = re.compile(r"\A[a-z0-9][a-z0-9_-]{0,23}\Z")
VIN_RE = re.compile(r"\A[A-HJ-NPR-Z0-9]{17}\Z")
# Account-level topics directly below the prefix: no vehicle may be called so.
RESERVED_IDS = frozenset({"set", "cmd", "info", "status", "state", "error", "vehicles", "cmd_result", "mode"})
# Retained topics of the single-vehicle layout before 0.4.0; deleted at start.
# Retained topics below <prefix><id>/: deleted when an id is no longer used
# (renamed, removed, or an automatic carN that is gone from the account).
VEHICLE_RETAINED = ("state", "mode", "info/vin", "info/model", "info/model_year",
                    "info/image_url", "info/image_rotate")
LEGACY_RETAINED = ("mode", "info/vin", "info/model", "info/model_year", "info/image_url", "info/image_rotate")
MODE_ALIASES = {"0": "away", "1": "home", "2": "charging"}

# section name -> Vehicle method (read-only)
FAST = {
    "availability": "get_availability",
    "battery": "get_battery",
    "exterior": "get_exterior",
    "location": "get_location",
    "parked_location": "get_parked_location",
}
CHARGING = ("availability", "battery")
SLOW = {
    "odometer": "get_odometer",
    "health": "get_health",
    "climate": "get_climate",
    "target_soc": "get_target_soc",
    "amp_limit": "get_amp_limit",
    "weather": "get_weather",
}
STREAMS = ("battery", "exterior", "location")  # Vehicle.stream_<name>

CALL_TIMEOUT = 30

# Not every model offers every service (the Polestar 4 has no amp limit, for
# example). A SLOW section that fails this many times in a row is assumed to be
# unsupported: it is then only retried once a day, and quietly.
SLOW_MAX_FAILS = 3
SLOW_RETRY_S = 86400

# Command outcome. The library does NOT raise when the car refuses a command;
# the refusal is a status inside the response. Two shapes exist:
#   .response         InvocationResponse, .status is an InvocationStatus
#                     (lock, unlock, climate, honk_flash)
#   .response_status  ResponseStatus, .status is a ResponseStatusCode
#                     (target_soc, amp_limit)
# SENT counts as accepted, like the library's own CHRONOS_SUCCESS_STATES: the
# command left the cloud, the car confirms later through the regular state.
INVOCATION_OK = {"SENT", "DELIVERED", "SUCCESS"}
RESPONSE_STATUS_OK = {"SUCCESS", "WARNING"}
# A third shape: start_charging()/stop_charging() (charge now, i.e. the
# StartOverrideChargeTimer / StopOverrideChargeTimer calls) return a bare code.
# Since 0.4.0 (checked against 0.4.0b5) it is a ResponseStatusCode the library
# maps itself: SUCCESS (1) only when the car side said SUCCESS, else ERROR (3)
# or UNDEFINED (0). Note: 3 is NOT success here, unlike the chronos lifecycle
# enum. 0.3.x returned a plain int read from the wrong field (practically
# always 0); a plain int is judged the same way: only 1 is success.
CHARGE_NOW_SUCCESS = 1

# Charge now / stop: at least this long between two of them per vehicle, so a
# passing cloud in a PV-surplus logic does not toggle the charger every minute.
CHARGE_CMDS = ("charge_now", "charge_stop")
CHARGE_MIN_INTERVAL_S = 300
# After a charge command the car needs a moment before charging_status changes:
# battery is read right away and once more after this delay.
CHARGE_RECHECK_S = 45


# Vehicle picture: Polestar's own render of the configured car, as shown on the
# order page (right click on the car -> copy image address). Only that service
# is accepted; the query string is dropped and rebuilt with the chosen angle.
IMAGE_URL_RE = re.compile(r"\Ahttps://car-images\.polestar\.com/[A-Za-z0-9/_.\-]+\.png\Z")
IMAGE_ANGLES = range(0, 6)  # 0 side, 1 front 3/4, 2 front, 3 rear 3/4, 4 rear, 5 top
IMAGE_DEFAULT_ANGLE = 3
IMAGE_WIDTH = 960


def vehicle_image_url(entry: dict) -> str:
    """Image URL with the chosen angle for one vehicle entry, or ""."""
    ps = entry or {}
    base = str(ps.get("image_url") or "").strip().split("?", 1)[0]
    if not IMAGE_URL_RE.match(base):
        return ""
    try:
        angle = int(ps.get("image_angle", IMAGE_DEFAULT_ANGLE))
    except (TypeError, ValueError):
        angle = IMAGE_DEFAULT_ANGLE
    if angle not in IMAGE_ANGLES:
        angle = IMAGE_DEFAULT_ANGLE
    return f"{base}?angle={angle}&w={IMAGE_WIDTH}"


def vehicle_image_rotate(entry: dict) -> int:
    """Clockwise rotation for displays: 90 = top view upright (front up), as in the app.

    The image service cannot rotate; the display does it. Only meaningful for
    the top view (angle 5).
    """
    ps = entry or {}
    return 90 if str(ps.get("image_rotate", 0)) == "90" and str(ps.get("image_angle")) == "5" else 0


def command_outcome(resp) -> tuple[bool, str, str]:
    """(accepted, status name, message) for a command response."""
    if isinstance(resp, int) and not isinstance(resp, bool):
        ok = int(resp) == CHARGE_NOW_SUCCESS
        if isinstance(resp, enum.Enum):
            name = resp.name
        else:
            name = "SUCCESS" if ok else ("UNDEFINED" if int(resp) == 0 else f"STATUS_{int(resp)}")
        return ok, name, ""
    inv = getattr(resp, "response", None)
    if inv is not None and hasattr(inv, "status"):
        name = getattr(inv.status, "name", str(inv.status))
        return name in INVOCATION_OK, name, getattr(inv, "message", "") or ""
    rs = getattr(resp, "response_status", None)
    if rs is not None and hasattr(rs, "status"):
        name = getattr(rs.status, "name", str(rs.status))
        return name in RESPONSE_STATUS_OK, name, ""
    if hasattr(resp, "response") or hasattr(resp, "response_status"):
        # The right shape, but the car sent no status at all.
        return False, "NO_RESPONSE", ""
    return True, "", ""  # an unknown shape (or demo): nothing to judge by


# ---------------------------------------------------------------- config -----

def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        data = {}
    return migrate_config(_merge(DEFAULT_CONFIG, data))


def migrate_config(cfg: dict) -> dict:
    """Single-vehicle settings (before 0.4.0) -> one entry "car1" in "vehicles".

    Only in memory; ajax.cgi writes the new form on the next save.
    """
    ps = cfg["polestar"]
    old = {k: ps.pop(k) for k in ("vin", "image_url", "image_angle", "image_rotate") if k in ps}
    if not cfg.get("vehicles") and (old.get("vin") or old.get("image_url")):
        cfg["vehicles"] = [{"id": "car1", "vin": old.get("vin", ""), "image_url": old.get("image_url", ""),
                            "image_angle": old.get("image_angle", IMAGE_DEFAULT_ANGLE),
                            "image_rotate": old.get("image_rotate", 0)}]
    cfg["vehicles"] = clean_vehicles(cfg.get("vehicles"))
    cfg["polling"] = clean_polling(cfg["polling"])
    return cfg


POLL_MIN_S = 30
POLL_MAX_S = 86400


def clean_polling(raw: dict) -> dict:
    """Intervals within POLL_MIN_S..POLL_MAX_S (ajax.cgi refuses others when saving).

    Guards against a hand-edited config.json: an interval of 0 would query the
    car without pause and could keep it awake (12 V battery).
    """
    out = dict(raw)
    for key, default in DEFAULT_CONFIG["polling"].items():
        try:
            val = int(raw.get(key, default))
        except (TypeError, ValueError):
            val = default
        clamped = min(max(val, POLL_MIN_S), POLL_MAX_S)
        if clamped != val:
            log.warning("polling.%s=%r ausserhalb %d..%d s - %d s verwendet", key, raw.get(key),
                        POLL_MIN_S, POLL_MAX_S, clamped)
        out[key] = clamped
    return out


def clean_vehicles(raw) -> list[dict]:
    """Valid, unique entries only (ajax.cgi checks the same when saving)."""
    out: list[dict] = []
    ids: set[str] = set()
    vins: set[str] = set()
    for e in raw if isinstance(raw, list) else []:
        if not isinstance(e, dict):
            continue
        vid = str(e.get("id") or "").strip().lower()
        vin = str(e.get("vin") or "").strip().upper()
        if not VEHICLE_ID_RE.match(vid) or vid in RESERVED_IDS or vid in ids:
            log.warning("Fahrzeug-Kennung %r ungueltig oder doppelt - Eintrag ignoriert", vid)
            continue
        if vin and (not VIN_RE.match(vin) or vin in vins):
            log.warning("VIN von %s ungueltig oder doppelt - Eintrag ignoriert", vid)
            continue
        ids.add(vid)
        if vin:
            vins.add(vin)
        out.append({"id": vid, "vin": vin, "image_url": str(e.get("image_url") or ""),
                    "image_angle": e.get("image_angle", IMAGE_DEFAULT_ANGLE),
                    "image_rotate": e.get("image_rotate", 0)})
        if len(out) >= MAX_VEHICLES:
            break
    return out


# ---------------------------------------------------------------- secrets ----
# AES-256-GCM, key in secret.key next to config.json (same scheme as easeemqtt).
# Stored form: "enc:" + base64(nonce12 || ciphertext || tag).

def _key(config_path: Path, create: bool) -> bytes:
    kp = config_path.parent / "secret.key"
    if kp.exists() and kp.stat().st_size == 32:
        return kp.read_bytes()
    if not create:
        raise FileNotFoundError(kp)
    key = os.urandom(32)
    fd = os.open(kp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key)
    return key


def encrypt(config_path: Path, plaintext: str) -> str:
    if not plaintext:
        return ""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    ct = AESGCM(_key(config_path, True)).encrypt(nonce, plaintext.encode(), None)
    return "enc:" + base64.b64encode(nonce + ct).decode()


def decrypt(config_path: Path, value: str) -> str:
    if not value.startswith("enc:"):
        return value  # plaintext (hand-edited config)
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    raw = base64.b64decode(value[4:])
    return AESGCM(_key(config_path, False)).decrypt(raw[:12], raw[12:], None).decode()


# ---------------------------------------------------------------- flatten ----

def _join(prefix: str, name: str) -> str:
    return f"{prefix}/{name}" if prefix else name


def flatten(obj, prefix: str = ""):
    """Yield (subtopic, scalar) pairs. IntEnums give value + <name>_name."""
    if obj is None:
        return
    if isinstance(obj, enum.Enum):
        if isinstance(obj, int):
            yield prefix, int(obj.value)
            yield f"{prefix}_name", obj.name
        else:
            yield prefix, obj.name
        return
    if isinstance(obj, bool):
        yield prefix, int(obj)
        return
    if isinstance(obj, (int, float, str)):
        yield prefix, obj
        return
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        for f in dataclasses.fields(obj):
            yield from flatten(getattr(obj, f.name), _join(prefix, f.name))
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from flatten(v, _join(prefix, str(k)))
        return
    if isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from flatten(v, _join(prefix, str(i)))
        return
    if isinstance(obj, (bytes, bytearray)):
        return
    yield prefix, str(obj)


def fmt(value) -> str:
    if isinstance(value, float):
        return repr(round(value, 6))
    return str(value)


# ---------------------------------------------------------- MQTT publishers --

def resolve_broker(cfg: dict) -> dict:
    # The watchdog hands over the broker details LoxBerry currently has
    # (LoxBerry::IO::mqtt_connectiondetails) - they always win.
    if os.environ.get("POLESTARMQTT_MQTT_HOST"):
        return {"host": os.environ["POLESTARMQTT_MQTT_HOST"],
                "port": int(os.environ.get("POLESTARMQTT_MQTT_PORT") or 1883),
                "username": os.environ.get("POLESTARMQTT_MQTT_USER", ""),
                "password": os.environ.get("POLESTARMQTT_MQTT_PASS", "")}
    m = cfg["mqtt"]
    if m.get("use_local_broker", True) or not m.get("host"):
        try:
            g = json.loads((LBHOME / "config/system/general.json").read_text()).get("Mqtt", {})
            if g.get("Brokerhost"):
                return {"host": g["Brokerhost"], "port": int(g.get("Brokerport") or 1883),
                        "username": g.get("Brokeruser", ""), "password": g.get("Brokerpass", "")}
        except (OSError, ValueError) as exc:
            log.warning("general.json nicht lesbar: %s", exc)
        if m.get("use_local_broker", True):
            return {"host": "localhost", "port": 1883, "username": "", "password": ""}
    return {"host": m["host"], "port": int(m.get("port") or 1883),
            "username": m.get("username", ""), "password": m.get("password", "")}


# Topics the bridge listens to, below the prefix. None of them may match what
# the bridge publishes itself (<id>/cmd_result, <id>/mode, <id>/state, ...).
SUBSCRIPTIONS = (
    "set/#",      # set/mode for all vehicles
    "cmd/#",      # cmd/<name> while exactly one vehicle is online
    "+/set/#",    # <id>/set/mode
    "+/cmd/#",    # <id>/cmd/<name>
    "+/state",    # retained: which vehicle ids the broker still holds
)


class MqttPublisher:
    def __init__(self, cfg: dict, config_path: Path):
        self.prefix = _prefix(cfg)
        self.cfg = cfg
        self.config_path = config_path
        self.client = None
        # Retained values, sent again on every (re)connect: paho drops QoS-0
        # messages published while not connected (e.g. right after the start),
        # and a restarted broker may have lost them.
        self._retained: dict[str, str] = {}
        self._lock = threading.Lock()

    def start(self, handler) -> None:
        import paho.mqtt.client as mqtt
        b = resolve_broker(self.cfg)
        pw = b["password"]
        try:
            pw = decrypt(self.config_path, pw)
        except Exception:  # noqa: BLE001
            pass
        bindir = str(Path(__file__).resolve().parent)
        if bindir not in sys.path:
            sys.path.insert(0, bindir)
        import mqtttls
        host, port, ctx = mqtttls.broker_target(self.cfg["mqtt"], b, self.config_path)
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.cfg["mqtt"].get("client_id") or "polestarmqtt")
        if b["username"]:
            c.username_pw_set(b["username"], pw)
        if ctx:
            c.tls_set_context(ctx)
        elif host not in ("localhost", "127.0.0.1", "::1"):
            log.warning("MQTT ohne TLS (%s:%s): Zugangsdaten gehen unverschlüsselt über das Netz", host, port)
        c.will_set(self.prefix + "status", "offline", retain=True)
        prefix = self.prefix

        def on_connect(cl, _u, _f, rc, _p=None):
            log.info("MQTT verbunden (%s:%s, %s) rc=%s", host, port, "TLS" if ctx else "ohne TLS", rc)
            for sub in SUBSCRIPTIONS:
                cl.subscribe(prefix + sub)
            cl.publish(prefix + "status", "online", retain=True)
            with self._lock:
                pending = list(self._retained.items())
            for sub, val in pending:
                cl.publish(prefix + sub, val, retain=True)

        c.on_connect = on_connect
        c.on_message = lambda _c, _u, m: handler(m.topic, m.payload.decode(errors="replace").strip(),
                                                 bool(m.retain))
        c.reconnect_delay_set(2, 60)
        c.connect_async(host, port, 30)
        c.loop_start()
        self.client = c

    def publish(self, sub: str, value, retain: bool = False) -> None:
        text = fmt(value)
        if retain:
            with self._lock:
                if text == "":
                    self._retained.pop(sub, None)  # an empty retained message deletes the topic
                else:
                    self._retained[sub] = text
        if self.client:
            self.client.publish(self.prefix + sub, text, retain=retain)

    def stop(self) -> None:
        if self.client:
            self.client.publish(self.prefix + "status", "offline", retain=True).wait_for_publish(3)
            self.client.loop_stop()
            self.client.disconnect()


class PrintPublisher:
    """For --print / tests: no broker, just stdout. Records everything."""

    def __init__(self, cfg: dict):
        self.prefix = _prefix(cfg)
        self.sent: list[tuple[str, str]] = []
        self.handler = None

    def start(self, handler) -> None:
        self.handler = handler

    def publish(self, sub: str, value, retain: bool = False) -> None:
        self.sent.append((sub, fmt(value)))
        print(f"{self.prefix}{sub} = {fmt(value)}{'  [retain]' if retain else ''}", flush=True)

    def stop(self) -> None:
        pass


def _prefix(cfg: dict) -> str:
    p = cfg["mqtt"].get("topic_prefix") or "polestar/"
    return p if p.endswith("/") else p + "/"


# ----------------------------------------------------------------- vehicle ---

class NoVehicle(Exception):
    pass


@contextlib.asynccontextmanager
async def open_real(cfg: dict, config_path: Path):
    """Logs in and yields ALL vehicles of the account; assign_vehicles() maps them."""
    from polestar_api import PolestarApi
    from polestar_api.auth import FileTokenStore

    ps = cfg["polestar"]
    password = decrypt(config_path, ps["password"])
    store = FileTokenStore(config_path.parent / "token.json")
    async with PolestarApi(ps["email"], password, token_store=store) as api:
        cars = await api.get_vehicles()
        # Guest users (e.g. a loan car shared with this Polestar ID) do not get
        # the car in the account's list, but can still reach it by its VIN.
        # The library has no public constructor for that; same call as its own.
        from polestar_api.vehicle import Vehicle
        yield add_guest_vehicles(cfg["vehicles"], list(cars or []),
                                 lambda vin: Vehicle(vin=vin, connection=api._connection))


def add_guest_vehicles(entries: list[dict], cars: list, make) -> list:
    """Cars of the account plus one guest car for every configured VIN not among them.

    The account's vehicle list only holds cars the Polestar ID owns; a car it is
    only a guest of (loan car, shared car) is missing there but answers by VIN.
    """
    known = {c.vin for c in cars}
    result = list(cars)
    for e in entries:
        if e["vin"] and e["vin"] not in known:
            car = make(e["vin"])
            car.guest = True
            log.info("%s: VIN nicht in der Fahrzeugliste des Kontos - wird als Gastfahrzeug abgefragt", e["id"])
            result.append(car)
            known.add(e["vin"])
    return result


def assign_vehicles(entries: list[dict], cars: list) -> dict[str, object]:
    """Topic id -> car, or None for a configured vehicle that is not in the account.

    1. entries with a VIN get exactly that car;
    2. entries without a VIN get the remaining cars, in account order;
    3. cars nobody configured become car1, car2, ... (first free number).
    """
    result: dict[str, object] = {}
    by_vin = {c.vin: c for c in cars}
    taken: set[str] = set()
    for e in entries:
        if e["vin"]:
            car = by_vin.get(e["vin"])
            result[e["id"]] = car
            if car is not None:
                taken.add(car.vin)
    free = [c for c in cars if c.vin not in taken]
    for e in entries:
        if not e["vin"]:
            result[e["id"]] = free.pop(0) if free else None
    n = 1
    for car in free:
        while f"car{n}" in result:
            n += 1
        result[f"car{n}"] = car
    return result


class VehicleWorker:
    """One vehicle: its topics below <prefix><id>/, mode, polls, streams, commands.

    Exists before the car is seen (configured entries), so mode and picture are
    there from the start, and survives a lost session (keeps the mode).
    """

    def __init__(self, bridge: "Bridge", vid: str, entry: dict | None):
        self.bridge = bridge
        self.id = vid
        self.entry = entry or {}
        default = bridge.cfg.get("default_mode")
        self.mode = default if default in MODES else "away"
        self.vehicle = None
        self._wake = asyncio.Event()
        self.cmds: asyncio.Queue = asyncio.Queue()
        self._streams: dict[str, asyncio.Task] = {}
        self._last_full = 0.0
        # SLOW section -> (consecutive failures, time of the last attempt)
        self._slow_fails: dict[str, tuple[int, float]] = {}
        # Monotonic time of the last charge_now/charge_stop sent to the car
        # (survives a lost session, so a reconnect does not reset the guard).
        self._last_charge_cmd: float | None = None
        self._rechecks: set[asyncio.Task] = set()

    def emit(self, sub: str, value, retain: bool = False) -> None:
        self.bridge.emit(f"{self.id}/{sub}", value, retain)

    def clear(self, sub: str) -> None:
        self.bridge.clear(f"{self.id}/{sub}")

    def announce(self) -> None:
        """Mode and picture: both known before the car is ever seen."""
        self.emit("mode", self.mode, retain=True)
        image = vehicle_image_url(self.entry)
        if image:
            self.emit("info/image_url", image, retain=True)
            self.emit("info/image_rotate", vehicle_image_rotate(self.entry), retain=True)
        else:
            self.clear("info/image_url")
            self.clear("info/image_rotate")

    def set_state(self, text: str) -> None:
        """online | offline (no session) | not_found (configured, not in the account)."""
        self.emit("state", text, retain=True)

    def set_mode(self, raw: str) -> None:
        mode = MODE_ALIASES.get(raw.strip(), raw.strip().lower())
        if mode not in MODES:
            log.warning("%s: ungueltiger Modus %r", self.id, raw)
            return
        if mode != self.mode:
            log.info("%s: Modus %s -> %s", self.id, self.mode, mode)
            self.mode = mode
            self._apply_streams()
            self._wake.set()
        self.emit("mode", self.mode, retain=True)

    def submit(self, name: str, payload: str) -> None:
        """Queue a command. Never for a car that is not online: a queued
        command would otherwise run whenever the car comes back (think unlock)."""
        if self.vehicle is None:
            self.emit("cmd_result", json.dumps({"cmd": name, "ok": False, "t": int(time.time()),
                                                "error": "vehicle not online"}))
            return
        self.cmds.put_nowait((name, payload))

    def publish_model(self, section: str, model) -> None:
        for sub, val in flatten(model, section):
            self.emit(sub, val)

    # -- session --
    def attach(self, car) -> list[asyncio.Task]:
        self.vehicle = car
        self.emit("info/vin", car.vin, retain=True)
        self.emit("info/model", getattr(car, "model_name", "") or "", retain=True)
        self.emit("info/model_year", getattr(car, "model_year", "") or "", retain=True)
        self.set_state("online")
        tasks = [asyncio.create_task(self._poll_loop(), name=f"poll-{self.id}"),
                 asyncio.create_task(self._cmd_loop(), name=f"cmd-{self.id}")]
        self._apply_streams()
        return tasks

    def detach(self) -> None:
        for t in list(self._streams.values()) + list(self._rechecks):
            t.cancel()
        self._streams.clear()
        self._rechecks.clear()
        self.vehicle = None
        while not self.cmds.empty():  # never run a stale command later
            self.cmds.get_nowait()
        self.set_state("offline")

    # -- streams --
    def _apply_streams(self) -> None:
        if self.vehicle is None:
            return
        wanted = set(STREAMS) if self.mode == "away" else set()
        for name in list(self._streams):
            if name not in wanted:
                self._streams.pop(name).cancel()
                log.info("%s: Stream %s gestoppt", self.id, name)
        for name in wanted - set(self._streams):
            self._streams[name] = asyncio.create_task(self._stream_loop(name), name=f"stream-{self.id}-{name}")
            log.info("%s: Stream %s gestartet", self.id, name)

    async def _stream_loop(self, name: str) -> None:
        delay = 5
        while True:
            try:
                async for ev in getattr(self.vehicle, f"stream_{name}")():
                    delay = 5
                    self.publish_model(name, ev)
                    self.emit("last_update", int(time.time()))
                log.warning("%s: Stream %s beendet", self.id, name)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                log.warning("%s: Stream %s: %s: %s", self.id, name, type(exc).__name__, exc)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 300)

    # -- polling --
    async def _poll_once(self) -> None:
        now = time.time()
        sections = {n: FAST[n] for n in (CHARGING if self.mode == "charging" else FAST)}
        if now - self._last_full >= self.bridge.cfg["polling"]["full_refresh_s"]:
            for name, method in SLOW.items():
                fails, last = self._slow_fails.get(name, (0, 0.0))
                if fails < SLOW_MAX_FAILS or now - last >= SLOW_RETRY_S:
                    sections[name] = method
            self._last_full = now
        ok = 0
        for name, method in sections.items():
            try:
                res = await asyncio.wait_for(getattr(self.vehicle, method)(), CALL_TIMEOUT)
                self.publish_model(name, res)
                ok += 1
                if self._slow_fails.pop(name, None) and name in SLOW:
                    log.info("%s: Abschnitt %s liefert wieder Daten", self.id, name)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                self._poll_failed(name, exc, now)
        self.emit("last_poll", int(time.time()))
        log.debug("%s: Poll (%s): %d/%d Abschnitte ok", self.id, self.mode, ok, len(sections))

    def _poll_failed(self, name: str, exc: Exception, now: float) -> None:
        detail = f"{type(exc).__name__}: {exc}"
        if name not in SLOW:
            log.warning("%s: Poll %s: %s", self.id, name, detail)
            return
        fails = self._slow_fails.get(name, (0, 0.0))[0] + 1
        self._slow_fails[name] = (fails, now)
        if fails < SLOW_MAX_FAILS:
            log.warning("%s: Poll %s: %s", self.id, name, detail)
        elif fails == SLOW_MAX_FAILS:
            log.warning("%s: Poll %s: %s - %d Fehler in Folge, das Fahrzeug bietet diesen Dienst "
                        "wohl nicht an; nur noch einmal taeglich versucht", self.id, name, detail, fails)
        else:
            log.debug("%s: Poll %s (ausgesetzt): %s", self.id, name, detail)

    async def _read_battery(self) -> None:
        """Battery only, e.g. right after a charge command (charging_status)."""
        try:
            res = await asyncio.wait_for(self.vehicle.get_battery(), CALL_TIMEOUT)
            self.publish_model("battery", res)
            self.emit("last_poll", int(time.time()))
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("%s: Poll battery: %s: %s", self.id, type(exc).__name__, exc)

    def _battery_recheck(self, delay: float) -> None:
        async def later():
            await asyncio.sleep(delay)
            await self._read_battery()
        t = asyncio.create_task(later(), name=f"recheck-{self.id}")
        self._rechecks.add(t)
        t.add_done_callback(self._rechecks.discard)

    def _charge_wait(self) -> int:
        """Seconds until the next charge command is allowed (0 = now)."""
        if self._last_charge_cmd is None:
            return 0
        return max(0, int(self._last_charge_cmd + CHARGE_MIN_INTERVAL_S - time.monotonic() + 0.999))

    async def _poll_loop(self) -> None:
        pc = self.bridge.cfg["polling"]
        interval = {"home": pc["home_s"], "away": pc["away_s"], "charging": pc["charging_s"]}
        while True:
            self._wake.clear()
            await self._poll_once()
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._wake.wait(), interval[self.mode])

    # -- commands --
    async def _cmd_loop(self) -> None:
        v = self.vehicle
        table = {
            "lock": lambda p: v.lock(),
            "unlock": lambda p: v.unlock(),
            "climate_start": lambda p: v.start_climate(temperature=_num(p, 21.0, 15.0, 28.0)),
            "climate_stop": lambda p: v.stop_climate(),
            "target_soc": lambda p: v.set_target_soc(int(_num(p, None, 20, 100))),
            "amp_limit": lambda p: v.set_amp_limit(int(_num(p, None, 6, 32))),
            "honk_flash": lambda p: v.honk_flash(),
            # Only overrides an active charge schedule (StartOverrideChargeTimer /
            # StopOverrideChargeTimer); without a schedule the car charges anyway.
            "charge_now": lambda p: v.start_charging(),
            "charge_stop": lambda p: v.stop_charging(),
        }
        while True:
            name, payload = await self.cmds.get()
            ps = self.bridge.cfg["polestar"]
            res = {"cmd": name, "ok": False, "t": int(time.time())}
            sent = False  # the command went out to the car (whatever the result)
            try:
                if name == "refresh":
                    self._wake.set()
                    res["ok"] = True
                elif name not in table:
                    res["error"] = "unknown command"
                elif not ps.get("allow_commands"):
                    res["error"] = "commands disabled in config"
                elif name == "unlock" and not ps.get("allow_unlock"):
                    res["error"] = "unlock disabled in config"
                elif name in CHARGE_CMDS and not ps.get("allow_charge"):
                    res["error"] = "charge commands disabled in config"
                elif name in CHARGE_CMDS and self._charge_wait():
                    res["error"] = f"too soon after the last charge command, retry in {self._charge_wait()} s"
                else:
                    call = table[name](payload)  # a bad payload raises here, before anything is sent
                    if name in CHARGE_CMDS:
                        # Counts from the attempt, not the result: a refused or
                        # timed-out command may still have reached the car.
                        self._last_charge_cmd = time.monotonic()
                    sent = True
                    resp = await asyncio.wait_for(call, CALL_TIMEOUT)
                    accepted, status, message = command_outcome(resp)
                    res["ok"] = accepted
                    if status:
                        res["status"] = status
                    if not accepted:
                        res["error"] = message or f"refused by vehicle ({status})"
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                res["error"] = f"{type(exc).__name__}: {exc}"
            log.info("%s: Befehl %s: %s", self.id, name, res)
            self.emit("cmd_result", json.dumps(res))
            if sent and name in CHARGE_CMDS:
                # charging_status should show the new state soon: battery now,
                # and again once the car has reacted. Also after an error - the
                # command may have reached the car anyway.
                await self._read_battery()
                self._battery_recheck(CHARGE_RECHECK_S)
            elif sent:
                self._wake.set()  # re-read state right after a command


# ------------------------------------------------------------------ bridge ---

class Bridge:
    """The account: one Polestar session, MQTT, and one VehicleWorker per car."""

    def __init__(self, cfg: dict, config_path: Path, publisher, opener):
        self.cfg = cfg
        self.config_path = config_path
        self.pub = publisher
        self.opener = opener
        self.workers: dict[str, VehicleWorker] = {}
        self.loop: asyncio.AbstractEventLoop | None = None
        self._stop = asyncio.Event()
        # Snapshot of everything published, for the web UI and the healthcheck
        # (no MQTT client needed on the Perl side). Lives on tmpfs: no SD wear.
        self.snapshot: dict[str, str] = {}
        self._dirty = False
        rd = os.environ.get("POLESTARMQTT_RUNDIR")
        self.snapshot_file = Path(rd) / "state.json" if rd else None
        # Vehicle ids that still have a retained <id>/state on the broker, and
        # the ids in use once that is known (None until then).
        self.seen_ids: set[str] = set()
        self.known_ids: set[str] | None = None

    def emit(self, sub: str, value, retain: bool = False) -> None:
        self.pub.publish(sub, value, retain)
        self.snapshot[sub] = fmt(value)
        self._dirty = True

    def clear(self, sub: str) -> None:
        """Remove a retained topic: an empty retained message deletes it on the broker.

        Always sent, not only when the snapshot knows the topic: after a restart
        the snapshot is empty, but the broker still holds the old retained value.
        """
        self.pub.publish(sub, "", retain=True)
        if self.snapshot.pop(sub, None) is not None:
            self._dirty = True

    def write_snapshot(self) -> None:
        if not self.snapshot_file or not self._dirty:
            return
        data = {"updated": int(time.time()), "pid": os.getpid(), "lib_version": lib_version(),
                "values": self.snapshot}
        tmp = self.snapshot_file.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False))
            tmp.replace(self.snapshot_file)
            self._dirty = False
        except OSError as exc:
            log.warning("state.json nicht schreibbar: %s", exc)

    async def _snapshot_loop(self) -> None:
        while True:
            await asyncio.sleep(3)
            self.write_snapshot()

    def state(self, text: str) -> None:
        log.info("state: %s", text)
        self.emit("state", text, retain=True)

    # -- vehicles --
    def worker(self, vid: str, entry: dict | None = None) -> VehicleWorker:
        w = self.workers.get(vid)
        if w is None:
            w = self.workers[vid] = VehicleWorker(self, vid, entry)
            w.announce()
            w.set_state("offline")
        return w

    def sync_workers(self) -> None:
        """A worker for every configured vehicle; picture/entry refreshed from cfg."""
        for e in self.cfg["vehicles"]:
            w = self.worker(e["id"], e)
            w.entry = e
            w.announce()

    def forget(self, vid: str) -> None:
        """Remove a vehicle id that is no longer in use: retained topics and UI values."""
        log.info("%s: Kennung nicht mehr verwendet, Topics werden gelöscht", vid)
        self.workers.pop(vid, None)
        self.seen_ids.discard(vid)
        for sub in VEHICLE_RETAINED:
            self.clear(f"{vid}/{sub}")
        for key in [k for k in self.snapshot if k.startswith(vid + "/")]:
            del self.snapshot[key]
            self._dirty = True

    def prune(self, keep: set[str]) -> None:
        """Called once the vehicles are known: everything else goes."""
        self.known_ids = set(keep)
        stale = (self.seen_ids | set(self.workers)) - self.known_ids
        for vid in sorted(stale):
            w = self.workers.get(vid)
            if w is None or w.vehicle is None:
                self.forget(vid)

    # -- incoming MQTT (called from paho thread) --
    def handle_message_threadsafe(self, topic: str, payload: str, retained: bool = False) -> None:
        if self.loop:
            self.loop.call_soon_threadsafe(self.handle_message, topic, payload, retained)

    def handle_message(self, topic: str, payload: str, retained: bool = False) -> None:
        sub = topic[len(self.pub.prefix):] if topic.startswith(self.pub.prefix) else topic
        parts = sub.split("/")
        if retained and "cmd" in parts[:2]:
            # A retained command would run again after every reconnect of the
            # bridge (restart, broker restart, update) - think unlock. Never
            # executed, and not deleted either: deleting means publishing an
            # empty message, which would itself arrive as a command.
            log.error("Befehl %s als retained Nachricht ignoriert - in Loxone/MQTT ohne Retain senden "
                      "und das retained Topic am Broker loeschen", topic)
            res = None
            if len(parts) == 2 and parts[0] == "cmd":
                res, emit = parts[1], self.emit
            elif len(parts) == 3 and parts[1] == "cmd" and parts[0] in self.workers:
                res, emit = parts[2], self.workers[parts[0]].emit
            if res:  # to cmd_result, never to a cmd topic
                emit("cmd_result", json.dumps({"cmd": res, "ok": False, "t": int(time.time()),
                                               "error": "retained ignored"}))
            return
        if len(parts) == 2 and parts[1] == "state":  # retained state of a vehicle id
            vid = parts[0]
            if not VEHICLE_ID_RE.fullmatch(vid) or vid in RESERVED_IDS:
                return
            if not payload:
                self.seen_ids.discard(vid)
            elif vid not in self.workers:
                self.seen_ids.add(vid)
                if self.known_ids is not None and vid not in self.known_ids:
                    self.forget(vid)
            return
        if sub == "set/mode":                       # all vehicles
            for w in self.workers.values():
                w.set_mode(payload)
        elif len(parts) == 2 and parts[0] == "cmd":  # only unambiguous with one car online
            online = [w for w in self.workers.values() if w.vehicle is not None]
            if len(online) == 1:
                online[0].submit(parts[1], payload)
            else:
                why = "no vehicle online" if not online else "several vehicles: use <vehicle>/cmd/..."
                self.emit("cmd_result", json.dumps({"cmd": parts[1], "ok": False, "t": int(time.time()),
                                                    "error": why}))
        elif len(parts) >= 3 and parts[0] in self.workers:
            w = self.workers[parts[0]]
            if parts[1:] == ["set", "mode"]:
                w.set_mode(payload)
            elif parts[1] == "cmd" and len(parts) == 3:
                w.submit(parts[2], payload)

    # -- main --
    async def run(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.pub.start(self.handle_message_threadsafe)
        for sub in LEGACY_RETAINED:   # single-vehicle layout before 0.4.0
            self.clear(sub)
        self.emit("info/lib_version", lib_version(), retain=True)
        self.sync_workers()
        snap_task = asyncio.create_task(self._snapshot_loop(), name="snapshot")
        backoff = 15
        try:
            while not self._stop.is_set():
                ps = self.cfg["polestar"]
                if not ps.get("email") or not ps.get("password"):
                    self.state("unconfigured")
                    await self._sleep(30)
                    self.cfg = load_config(self.config_path)
                    self.sync_workers()
                    continue
                try:
                    self.state("connecting")
                    async with self.opener(self.cfg, self.config_path) as cars:
                        await self._session(list(cars or []))
                        backoff = 15
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    kind = type(exc).__name__
                    log.error("Sitzung beendet: %s: %s", kind, exc)
                    if kind in ("AuthError", "MfaRequiredError", "TokenExpiredError"):
                        self.state("auth_error")
                        backoff = max(backoff, 900)
                    elif kind == "NoVehicle":
                        self.state("no_vehicle")
                        self.prune({e["id"] for e in self.cfg["vehicles"]})
                        backoff = max(backoff, 300)
                    else:
                        self.state("error")
                    self.emit("error", f"{kind}: {exc}", retain=True)
                    await self._sleep(backoff)
                    backoff = min(backoff * 2, 1800)
                    self.cfg = load_config(self.config_path)
                    self.sync_workers()
                    if kind == "NoVehicle":   # the account is known to be empty
                        self.prune({e["id"] for e in self.cfg["vehicles"]})
        finally:
            snap_task.cancel()
            self.write_snapshot()
            self.pub.stop()

    async def _session(self, cars: list) -> None:
        if not cars:
            raise NoVehicle("kein Fahrzeug im Polestar-Konto (Gastzugang, z. B. Leihwagen: "
                            "VIN in den Einstellungen eintragen)")
        configured = {e["id"] for e in self.cfg["vehicles"]}
        tasks: list[asyncio.Task] = []
        listing = []
        assigned = assign_vehicles(self.cfg["vehicles"], cars)
        self.prune(set(assigned))
        for vid, car in assigned.items():
            w = self.worker(vid)
            if car is None:
                log.warning("%s: konfiguriertes Fahrzeug nicht im Polestar-Konto", vid)
                w.set_state("not_found")
                continue
            if vid not in configured and len(cars) > 1:
                log.info("%s: %s (%s) ohne eigenen Eintrag - Kennung und VIN in den Einstellungen "
                         "festlegen, damit die Zuordnung stabil bleibt", vid, getattr(car, "model_name", ""), car.vin)
            tasks += w.attach(car)
            listing.append({"id": vid, "vin": car.vin, "model": getattr(car, "model_name", "") or "",
                            "model_year": getattr(car, "model_year", "") or "", "configured": vid in configured,
                            "guest": bool(getattr(car, "guest", False))})
        self.emit("vehicles", json.dumps(listing, ensure_ascii=False), retain=True)
        self.state("online")
        self.clear("error")  # the last session's error is history now
        stop_task = asyncio.create_task(self._stop.wait(), name="stop")
        try:
            done, _ = await asyncio.wait(tasks + [stop_task], return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                if t is not stop_task:
                    t.result()  # re-raises the error of a crashed vehicle loop
        finally:
            stop_task.cancel()
            for t in tasks:
                t.cancel()
            for w in self.workers.values():
                if w.vehicle is not None:
                    w.detach()

    async def _sleep(self, seconds: float) -> None:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._stop.wait(), seconds)

    def request_stop(self) -> None:
        self._stop.set()


def lib_version() -> str:
    try:
        from importlib.metadata import version
        return version("unofficial-polestar-api")
    except Exception:  # noqa: BLE001 - demo mode / lib missing
        return ""


def _num(payload: str, default, lo, hi) -> float:
    try:
        val = float(payload.replace(",", "."))
    except ValueError:
        if default is None:
            raise ValueError(f"numeric payload required, got {payload!r}")
        val = default
    if not lo <= val <= hi:
        raise ValueError(f"{val} outside {lo}..{hi}")
    return val


# -------------------------------------------------------------------- demo ---

class ChargingStatus(enum.IntEnum):
    UNSPECIFIED = 0
    CHARGING = 1
    IDLE = 2


@dataclasses.dataclass(frozen=True)
class _DemoBattery:
    charge_level: int
    range_km: int
    charging_status: ChargingStatus
    plugged: bool


class DemoVehicle:
    def __init__(self, vin: str = "DEMXA000000000001", model_name: str = "Polestar 4 (Demo)",
                 model_year: int = 2026, soc: int = 62):
        self.vin = vin
        self.model_name = model_name
        self.model_year = model_year
        self.soc = soc

    async def get_battery(self):
        return _DemoBattery(self.soc, int(self.soc * 4.5), ChargingStatus.IDLE, False)

    async def get_availability(self):
        return {"online": True, "reason": "none"}

    async def get_location(self):
        return {"latitude": 50.5, "longitude": 10.4}

    async def stream_battery(self):
        while True:
            await asyncio.sleep(2)
            self.soc = min(100, self.soc + 1)
            yield _DemoBattery(self.soc, int(self.soc * 4.5), ChargingStatus.CHARGING, True)

    async def stream_exterior(self):
        await asyncio.sleep(3600)
        yield  # pragma: no cover

    async def stream_location(self):
        await asyncio.sleep(3600)
        yield  # pragma: no cover

    async def start_charging(self):
        return 1  # like the library: bare status code, 1 = SUCCESS

    async def stop_charging(self):
        return 1

    def __getattr__(self, name):
        if name.startswith("get_") or name.startswith("is_"):
            async def _none():
                return None
            return _none
        if name in ("lock", "unlock", "start_climate", "stop_climate", "set_target_soc", "set_amp_limit", "honk_flash"):
            async def _ok(*a, **k):
                return {"ok": True, "args": a, "kw": k}
            return _ok
        raise AttributeError(name)


DEMO_CARS = (("DEMXA000000000001", "Polestar 4 (Demo)", 2026, 62),
             ("DEMXA000000000002", "Polestar 2 (Demo)", 2024, 35))


@contextlib.asynccontextmanager
async def open_demo(cfg, config_path):
    yield add_guest_vehicles(cfg["vehicles"], [DemoVehicle(*c) for c in DEMO_CARS],
                             lambda vin: DemoVehicle(vin, "Polestar 2 (Demo, Gast)", 2022, 48))


# --------------------------------------------------------------------- cli ---

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", default="run", choices=["run", "encrypt", "decrypt"])
    ap.add_argument("--config", default=os.environ.get("POLESTARMQTT_CONFIG", str(DEFAULT_CONFIG_PATH)))
    ap.add_argument("--demo", action="store_true", help="fake vehicle, no Polestar login")
    ap.add_argument("--print", dest="print_only", action="store_true", help="print topics instead of MQTT")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    config_path = Path(args.config)

    if args.action in ("encrypt", "decrypt"):
        text = sys.stdin.read().rstrip("\n")
        sys.stdout.write((encrypt if args.action == "encrypt" else decrypt)(config_path, text) + "\n")
        return 0

    # Level comes from the LoxBerry plugin log level via the watchdog (LOG_LEVEL).
    level = logging.DEBUG if args.verbose else getattr(
        logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO)
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    cfg = load_config(config_path)
    pub = PrintPublisher(cfg) if args.print_only else MqttPublisher(cfg, config_path)
    bridge = Bridge(cfg, config_path, pub, open_demo if args.demo else open_real)

    async def runner():
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            # Not available on Windows (manual tests on a dev machine).
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, bridge.request_stop)
        await bridge.run()

    asyncio.run(runner())
    return 0


if __name__ == "__main__":
    sys.exit(main())
