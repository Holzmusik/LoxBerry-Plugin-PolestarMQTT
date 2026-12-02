#!/usr/bin/env python3
"""Offline test of the Polestar bridge: no Polestar login, no MQTT broker.

    python3 tests/demo_test.py

Needs only the Python standard library; the Polestar library is replaced by the
built-in demo vehicle and by fake response objects that have the same shape as
the library's (checked against unofficial-polestar-api 0.3.3).
"""

from __future__ import annotations

import asyncio
import enum
import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path

BRIDGE = Path(__file__).resolve().parent.parent / "bin" / "polestar_bridge.py"
spec = importlib.util.spec_from_file_location("polestar_bridge", BRIDGE)
pb = importlib.util.module_from_spec(spec)
sys.modules["polestar_bridge"] = pb  # dataclasses in the module need this
spec.loader.exec_module(pb)

NO_CONFIG = Path(__file__).resolve().parent / "does-not-exist.json"


# --- fakes with the library's response shapes --------------------------------

class InvocationStatus(enum.IntEnum):
    UNKNOWN_ERROR = 0
    SENT = 1
    CAR_OFFLINE = 2
    DELIVERED = 4
    SUCCESS = 6


class ResponseStatusCode(enum.IntEnum):
    UNDEFINED = 0
    SUCCESS = 1
    WARNING = 2
    ERROR = 3


@dataclass(frozen=True)
class InvocationResponse:
    status: InvocationStatus = InvocationStatus.UNKNOWN_ERROR
    message: str = ""


@dataclass(frozen=True)
class LockResponse:  # like CarLockResponse / ClimatizationResponse
    response: InvocationResponse | None = None


@dataclass(frozen=True)
class ResponseStatus:
    status: ResponseStatusCode = ResponseStatusCode.UNDEFINED


@dataclass(frozen=True)
class SocResponse:  # like TargetSocResponse / AmpLimitResponse
    response_status: ResponseStatus | None = None
    target_level: int = 0


# --- tests -------------------------------------------------------------------

def make_bridge(**polestar):
    cfg = pb.load_config(NO_CONFIG)
    cfg["polestar"].update(email="demo@example.invalid", password="x", **polestar)
    pub = pb.PrintPublisher(cfg)
    return pb.Bridge(cfg, NO_CONFIG, pub, pb.open_demo), pub


def results(pub):
    return [json.loads(v) for s, v in pub.sent if s == "cmd_result"]


def test_command_outcome():
    co = pb.command_outcome
    assert co(LockResponse(InvocationResponse(InvocationStatus.SUCCESS)))[:2] == (True, "SUCCESS")
    assert co(LockResponse(InvocationResponse(InvocationStatus.SENT)))[0] is True
    assert co(LockResponse(InvocationResponse(InvocationStatus.CAR_OFFLINE)))[:2] == (False, "CAR_OFFLINE")
    assert co(LockResponse(InvocationResponse(InvocationStatus.UNKNOWN_ERROR, "boom"))) == \
        (False, "UNKNOWN_ERROR", "boom")
    assert co(LockResponse(None))[:2] == (False, "NO_RESPONSE")
    assert co(SocResponse(ResponseStatus(ResponseStatusCode.SUCCESS)))[:2] == (True, "SUCCESS")
    assert co(SocResponse(ResponseStatus(ResponseStatusCode.ERROR)))[:2] == (False, "ERROR")
    assert co({"ok": True})[0] is True  # unknown shape: not judged


async def test_demo_run():
    bridge, pub = make_bridge(allow_commands=True)
    task = asyncio.create_task(bridge.run())
    await asyncio.sleep(1)
    bridge.handle_message("polestar/cmd/climate_start", "22")
    bridge.handle_message("polestar/cmd/unlock", "")
    bridge.handle_message("polestar/cmd/target_soc", "150")
    bridge.handle_message("polestar/set/mode", "2")
    await asyncio.sleep(1.5)
    bridge.request_stop()
    await task

    topics = dict(pub.sent)
    assert topics["state"] == "online"
    assert topics["info/vin"] == pb.DemoVehicle.vin
    assert topics["battery/charging_status_name"] in ("IDLE", "CHARGING")
    assert topics["mode"] == "charging"
    by_cmd = {r["cmd"]: r for r in results(pub)}
    assert by_cmd["climate_start"]["ok"] is True
    assert by_cmd["unlock"] == {**by_cmd["unlock"], "ok": False, "error": "unlock disabled in config"}
    assert by_cmd["target_soc"]["ok"] is False and "outside" in by_cmd["target_soc"]["error"]


async def test_refused_command_is_not_ok():
    bridge, pub = make_bridge(allow_commands=True)

    class OfflineCar(pb.DemoVehicle):
        async def lock(self):
            return LockResponse(InvocationResponse(InvocationStatus.CAR_OFFLINE))

    bridge.vehicle = OfflineCar()
    task = asyncio.create_task(bridge._cmd_loop())
    bridge.handle_message("polestar/cmd/lock", "")
    await asyncio.sleep(0.2)
    task.cancel()
    (res,) = results(pub)
    assert res["ok"] is False and res["status"] == "CAR_OFFLINE", res


async def test_unsupported_slow_section_is_suspended():
    bridge, pub = make_bridge()
    calls = {"amp": 0}

    class NoAmpLimit(pb.DemoVehicle):
        async def get_amp_limit(self):
            calls["amp"] += 1
            raise RuntimeError("UNIMPLEMENTED")

    bridge.vehicle = NoAmpLimit()
    bridge.cfg["polling"]["full_refresh_s"] = 0  # every poll is a full refresh
    for _ in range(pb.SLOW_MAX_FAILS + 3):
        await bridge._poll_once()
    assert calls["amp"] == pb.SLOW_MAX_FAILS, calls
    # Once a day it is tried again.
    fails, last = bridge._slow_fails["amp_limit"]
    bridge._slow_fails["amp_limit"] = (fails, last - pb.SLOW_RETRY_S)
    await bridge._poll_once()
    assert calls["amp"] == pb.SLOW_MAX_FAILS + 1, calls


async def test_error_cleared_when_online():
    bridge, pub = make_bridge()
    # A previous session failed (e.g. no vehicle in the account yet).
    bridge.emit("error", "NoVehicle: kein Fahrzeug im Polestar-Konto", retain=True)
    task = asyncio.create_task(bridge.run())
    await asyncio.sleep(0.5)
    bridge.request_stop()
    await task
    assert "error" not in bridge.snapshot, bridge.snapshot
    # The empty retained message deletes the topic on the broker.
    assert ("error", "") in pub.sent, pub.sent


def test_vehicle_image_url():
    base = "https://car-images.polestar.com/815/2027/summary-transparent/XCOMFO/PA/1/default.png"
    url = lambda **ps: pb.vehicle_image_url({"polestar": ps})
    assert url(image_url=base + "?angle=2&w=1920", image_angle=5) == base + "?angle=5&w=960"
    assert url(image_url=base) == base + "?angle=3&w=960"            # default: rear three-quarter
    assert url(image_url=base, image_angle=9) == base + "?angle=3&w=960"
    assert url(image_url="https://evil.example/x.png") == ""
    assert url(image_url="javascript:alert(1)") == ""
    assert url(image_url="") == ""
    rot = lambda **ps: pb.vehicle_image_rotate({"polestar": ps})
    assert rot(image_angle=5, image_rotate=90) == 90
    assert rot(image_angle=3, image_rotate=90) == 0                   # only the top view turns


def test_retained_values_resent_on_connect():
    pub = pb.MqttPublisher(pb.load_config(NO_CONFIG), NO_CONFIG)
    pub.publish("mode", "away", retain=True)        # before any connection: kept
    pub.publish("battery/charge_level", 50)         # not retained: not kept
    pub.publish("info/image_url", "x", retain=True)
    pub.publish("info/image_url", "", retain=True)  # empty = deleted
    assert pub._retained == {"mode": "away"}, pub._retained


def main() -> int:
    import contextlib
    import io
    tests = [test_command_outcome, test_demo_run, test_refused_command_is_not_ok,
             test_unsupported_slow_section_is_suspended, test_error_cleared_when_online,
             test_vehicle_image_url, test_retained_values_resent_on_connect]
    failed = 0
    for t in tests:
        try:
            with contextlib.redirect_stdout(io.StringIO()):  # PrintPublisher chatter
                r = t()
                if asyncio.iscoroutine(r):
                    asyncio.run(r)
            print(f"ok    {t.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {t.__name__}: {type(exc).__name__}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
