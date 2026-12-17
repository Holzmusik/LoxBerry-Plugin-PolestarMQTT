#!/usr/bin/env python3
"""Offline test of the Polestar bridge: no Polestar login, no MQTT broker.

    python3 tests/demo_test.py

Needs only the Python standard library; the Polestar library is replaced by the
built-in demo vehicle and by fake response objects that have the same shape as
the library's (checked against unofficial-polestar-api 0.3.3).
"""

from __future__ import annotations

import asyncio
import contextlib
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

def make_bridge(vehicles=None, **polestar):
    cfg = pb.load_config(NO_CONFIG)
    cfg["polestar"].update(email="demo@example.invalid", password="x", **polestar)
    cfg["vehicles"] = pb.clean_vehicles(vehicles or [])
    pub = pb.PrintPublisher(cfg)
    return pb.Bridge(cfg, NO_CONFIG, pub, pb.open_demo), pub


def results(pub, vid=""):
    key = f"{vid}/cmd_result" if vid else "cmd_result"
    return [json.loads(v) for s, v in pub.sent if s == key]


def car(vin, model="Polestar 4"):
    return pb.DemoVehicle(vin=vin, model_name=model)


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
    # charge now/stop (lib >= 0.4.0): ResponseStatusCode, only SUCCESS counts - 3 is ERROR here
    assert co(ResponseStatusCode.SUCCESS) == (True, "SUCCESS", "")
    assert co(ResponseStatusCode.ERROR)[:2] == (False, "ERROR")
    assert co(ResponseStatusCode.UNDEFINED)[:2] == (False, "UNDEFINED")
    # plain int (lib 0.3.x): same rule
    assert co(1)[:2] == (True, "SUCCESS") and co(0)[:2] == (False, "UNDEFINED")
    assert co(3)[:2] == (False, "STATUS_3")


def test_polling_clamped():
    cfg = pb.migrate_config(pb._merge(pb.DEFAULT_CONFIG, {"polling": {"home_s": 0, "away_s": "x",
                                                                      "charging_s": 10 ** 9}}))
    assert cfg["polling"] == {"home_s": 30, "away_s": 900, "charging_s": 86400, "full_refresh_s": 3600}


async def test_retained_command_ignored():
    bridge, pub = make_bridge(vehicles=[{"id": "p4"}], allow_commands=True, allow_unlock=True)
    bridge.sync_workers()
    w = bridge.workers["p4"]
    w.vehicle = pb.DemoVehicle()                   # online: the command would really run
    bridge.handle_message("polestar/p4/cmd/unlock", "", True)
    bridge.handle_message("polestar/cmd/lock", "", True)
    bridge.handle_message("polestar/nope/cmd/lock", "", True)      # unknown id: log only
    assert w.cmds.empty()
    r = results(pub, "p4")
    assert [(x["cmd"], x["ok"], x["error"]) for x in r] == [("unlock", False, "retained ignored")], r
    r = results(pub)
    assert [(x["cmd"], x["ok"], x["error"]) for x in r] == [("lock", False, "retained ignored")], r
    assert not [s for s, _ in pub.sent if "/cmd/" in "/" + s]      # never published to a cmd topic
    bridge.handle_message("polestar/p4/set/mode", "home", True)   # retained mode is fine
    assert w.mode == "home"


def _topic_matches(pattern, topic):
    p, t = pattern.split("/"), topic.split("/")
    for i, part in enumerate(p):
        if part == "#":
            return True
        if i >= len(t) or (part != "+" and part != t[i]):
            return False
    return len(p) == len(t)


def test_vehicle_topics_subscribed():
    import types
    subs = []

    class FakeClient:
        def __init__(self, *_a, **_k):
            pass

        def subscribe(self, topic):
            subs.append(topic)

        def publish(self, *_a, **_k):
            pass

        def __getattr__(self, _name):                         # will_set, connect_async, ...
            return lambda *_a, **_k: None

    fake = types.ModuleType("paho.mqtt.client")
    fake.Client = FakeClient
    fake.CallbackAPIVersion = types.SimpleNamespace(VERSION2=2)
    saved = {k: sys.modules.get(k) for k in ("paho", "paho.mqtt", "paho.mqtt.client")}
    sys.modules.update({"paho": types.ModuleType("paho"), "paho.mqtt": types.ModuleType("paho.mqtt"),
                        "paho.mqtt.client": fake})
    sys.modules["paho"].mqtt = sys.modules["paho.mqtt"]
    sys.modules["paho.mqtt"].client = fake
    try:
        cfg = pb.load_config(NO_CONFIG)
        cfg["mqtt"].update(use_local_broker=False, host="localhost")
        pub = pb.MqttPublisher(cfg, NO_CONFIG)
        pub.start(lambda *_a: None)
        pub.client.on_connect(pub.client, None, None, 0)
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v

    def heard(sub):
        return any(_topic_matches(s, "polestar/" + sub) for s in subs)

    for sub in ("sascha/cmd/refresh", "sascha/set/mode", "cmd/refresh", "set/mode", "sascha/state"):
        assert heard(sub), (sub, subs)
    # Nothing the bridge publishes itself may come back as a message.
    for sub in ("sascha/cmd_result", "cmd_result", "sascha/mode", "sascha/battery/charge_level",
                "sascha/info/image_url", "status", "state", "vehicles", "info/lib_version"):
        assert not heard(sub), (sub, subs)


async def test_charge_commands():
    bridge, pub = make_bridge(allow_commands=True)
    reads = {"battery": 0}
    sent = []

    class Car(pb.DemoVehicle):
        async def get_battery(self):
            reads["battery"] += 1
            return await super().get_battery()

        async def start_charging(self):
            sent.append("start")
            return ResponseStatusCode.ERROR

        async def stop_charging(self):
            sent.append("stop")
            return ResponseStatusCode.SUCCESS

    w = bridge.worker("car1")
    w.vehicle = Car()
    task = asyncio.create_task(w._cmd_loop())

    async def cmd(name):
        bridge.handle_message(f"polestar/car1/cmd/{name}", "")
        await asyncio.sleep(0.05)
        return results(pub, "car1")[-1]

    r = await cmd("charge_now")                               # own switch still off
    assert r["ok"] is False and r["error"] == "charge commands disabled in config" and not sent
    bridge.cfg["polestar"]["allow_charge"] = True
    r = await cmd("charge_now")
    assert r["ok"] is False and r["status"] == "ERROR" and sent == ["start"], r
    assert reads["battery"] == 1 and len(w._rechecks) == 1     # read now + once more later
    r = await cmd("charge_stop")                              # refused car still counts: too soon
    assert r["ok"] is False and "too soon" in r["error"] and sent == ["start"], r
    w._last_charge_cmd -= pb.CHARGE_MIN_INTERVAL_S
    r = await cmd("charge_stop")
    assert r["ok"] is True and r["status"] == "SUCCESS" and sent == ["start", "stop"], r
    task.cancel()
    w.detach()
    assert not w._rechecks


def test_assign_vehicles():
    a, b, c = car("A" * 17), car("B" * 17), car("C" * 17)
    E = lambda vid, vin="": {"id": vid, "vin": vin}
    # nothing configured: car1, car2 in account order
    assert pb.assign_vehicles([], [a, b]) == {"car1": a, "car2": b}
    # VIN entry wins regardless of order; VIN-less entry takes the next free car
    assert pb.assign_vehicles([E("p2", b.vin), E("p4")], [a, b]) == {"p2": b, "p4": a}
    # configured VIN not in the account -> None; the free car becomes car1
    assert pb.assign_vehicles([E("p4", c.vin)], [a]) == {"p4": None, "car1": a}
    # auto ids skip names that are already taken
    assert pb.assign_vehicles([E("car1", a.vin)], [a, b]) == {"car1": a, "car2": b}
    # more VIN-less entries than cars -> the rest get None
    assert pb.assign_vehicles([E("x"), E("y")], [a]) == {"x": a, "y": None}


def test_clean_and_migrate_config():
    vin = "LPSVSEDEEML123456"
    vs = pb.clean_vehicles([{"id": "P4", "vin": vin.lower()}, {"id": "p4"}, {"id": "state"},
                            {"id": "bad id"}, {"id": "p2", "vin": vin}, {"id": "p3", "vin": "123"}])
    # dup id, reserved id, invalid id, duplicate VIN and malformed VIN are dropped
    assert [(v["id"], v["vin"]) for v in vs] == [("p4", vin)], vs
    old = {"polestar": {"email": "e", "password": "p", "vin": vin,
                        "image_url": "https://car-images.polestar.com/1/default.png", "image_angle": 5},
           "vehicles": []}
    cfg = pb.migrate_config(pb._merge(pb.DEFAULT_CONFIG, old))
    assert "vin" not in cfg["polestar"] and "image_url" not in cfg["polestar"]
    assert cfg["vehicles"] == [{"id": "car1", "vin": vin, "image_url": old["polestar"]["image_url"],
                                "image_angle": 5, "image_rotate": 0}], cfg["vehicles"]


async def test_demo_run_two_vehicles():
    bridge, pub = make_bridge(vehicles=[{"id": "p4", "vin": "DEMXA000000000001"}], allow_commands=True)
    task = asyncio.create_task(bridge.run())
    await asyncio.sleep(1)
    bridge.handle_message("polestar/p4/cmd/climate_start", "22")
    bridge.handle_message("polestar/p4/cmd/unlock", "")
    bridge.handle_message("polestar/p4/cmd/target_soc", "150")
    bridge.handle_message("polestar/car1/set/mode", "2")       # only the second car
    bridge.handle_message("polestar/cmd/lock", "")             # ambiguous: two cars online
    await asyncio.sleep(1.5)
    bridge.request_stop()
    await task

    t = dict(pub.sent)
    assert t["state"] == "online"
    assert t["p4/info/vin"] == "DEMXA000000000001" and t["car1/info/vin"] == "DEMXA000000000002"
    assert t["p4/battery/charge_level"] and t["car1/battery/charge_level"]
    assert t["p4/mode"] == "away" and t["car1/mode"] == "charging"
    listing = {v["id"]: v for v in json.loads(t["vehicles"])}
    assert listing["p4"]["configured"] is True and listing["car1"]["configured"] is False
    by_cmd = {r["cmd"]: r for r in results(pub, "p4")}
    assert by_cmd["climate_start"]["ok"] is True
    assert by_cmd["unlock"]["ok"] is False and by_cmd["unlock"]["error"] == "unlock disabled in config"
    assert by_cmd["target_soc"]["ok"] is False and "outside" in by_cmd["target_soc"]["error"]
    (amb,) = results(pub)
    assert amb["ok"] is False and "several vehicles" in amb["error"]
    assert t["p4/state"] == "offline"                            # after stop
    assert ("info/vin", "") in pub.sent                         # old single-vehicle topic deleted


async def test_global_mode_and_single_vehicle_cmd():
    bridge, pub = make_bridge(allow_commands=True)
    one = car("A" * 17)

    @pb.contextlib.asynccontextmanager
    async def opener(cfg, path):
        yield [one]

    bridge.opener = opener
    task = asyncio.create_task(bridge.run())
    await asyncio.sleep(0.5)
    bridge.handle_message("polestar/set/mode", "home")         # all vehicles
    bridge.handle_message("polestar/cmd/honk_flash", "")       # one car online: accepted
    await asyncio.sleep(0.5)
    bridge.request_stop()
    await task
    t = dict(pub.sent)
    assert t["car1/mode"] == "home"
    assert results(pub, "car1")[0]["ok"] is True


async def test_command_for_offline_vehicle_is_not_queued():
    bridge, pub = make_bridge(vehicles=[{"id": "p4"}], allow_commands=True, allow_unlock=True)
    bridge.sync_workers()                      # p4 exists, but no session: offline
    bridge.handle_message("polestar/p4/cmd/unlock", "")
    (res,) = results(pub, "p4")
    assert res["ok"] is False and res["error"] == "vehicle not online"
    assert bridge.workers["p4"].cmds.empty()


async def test_refused_command_is_not_ok():
    bridge, pub = make_bridge(allow_commands=True)

    class OfflineCar(pb.DemoVehicle):
        async def lock(self):
            return LockResponse(InvocationResponse(InvocationStatus.CAR_OFFLINE))

    w = bridge.worker("car1")
    w.vehicle = OfflineCar()
    task = asyncio.create_task(w._cmd_loop())
    bridge.handle_message("polestar/car1/cmd/lock", "")
    await asyncio.sleep(0.2)
    task.cancel()
    (res,) = results(pub, "car1")
    assert res["ok"] is False and res["status"] == "CAR_OFFLINE", res


async def test_unsupported_slow_section_is_suspended():
    bridge, pub = make_bridge()
    calls = {"amp": 0}

    class NoAmpLimit(pb.DemoVehicle):
        async def get_amp_limit(self):
            calls["amp"] += 1
            raise RuntimeError("UNIMPLEMENTED")

    w = bridge.worker("car1")
    w.vehicle = NoAmpLimit()
    bridge.cfg["polling"]["full_refresh_s"] = 0  # every poll is a full refresh
    for _ in range(pb.SLOW_MAX_FAILS + 3):
        await w._poll_once()
    assert calls["amp"] == pb.SLOW_MAX_FAILS, calls
    # Once a day it is tried again.
    fails, last = w._slow_fails["amp_limit"]
    w._slow_fails["amp_limit"] = (fails, last - pb.SLOW_RETRY_S)
    await w._poll_once()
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


async def test_picture_published_before_the_car_is_known():
    base = "https://car-images.polestar.com/815/2027/summary-transparent/X/default.png"
    bridge, pub = make_bridge(vehicles=[{"id": "p4", "image_url": base, "image_angle": 5, "image_rotate": 90}])
    bridge.sync_workers()
    t = dict(pub.sent)
    assert t["p4/info/image_url"] == base + "?angle=5&w=960" and t["p4/info/image_rotate"] == "90"
    assert t["p4/state"] == "offline" and t["p4/mode"] == "away"


def test_vehicle_image_url():
    base = "https://car-images.polestar.com/815/2027/summary-transparent/XCOMFO/PA/1/default.png"
    url = lambda **e: pb.vehicle_image_url(e)
    assert url(image_url=base + "?angle=2&w=1920", image_angle=5) == base + "?angle=5&w=960"
    assert url(image_url=base) == base + "?angle=3&w=960"            # default: rear three-quarter
    assert url(image_url=base, image_angle=9) == base + "?angle=3&w=960"
    assert url(image_url="https://evil.example/x.png") == ""
    assert url(image_url="javascript:alert(1)") == ""
    assert url(image_url="") == ""
    rot = lambda **e: pb.vehicle_image_rotate(e)
    assert rot(image_angle=5, image_rotate=90) == 90
    assert rot(image_angle=3, image_rotate=90) == 0                   # only the top view turns


def test_retained_values_resent_on_connect():
    pub = pb.MqttPublisher(pb.load_config(NO_CONFIG), NO_CONFIG)
    pub.publish("car1/mode", "away", retain=True)        # before any connection: kept
    pub.publish("car1/battery/charge_level", 50)         # not retained: not kept
    pub.publish("car1/info/image_url", "x", retain=True)
    pub.publish("car1/info/image_url", "", retain=True)  # empty = deleted
    assert pub._retained == {"car1/mode": "away"}, pub._retained


async def _run_briefly(bridge, before=None):
    task = asyncio.create_task(bridge.run())
    await asyncio.sleep(0.05)
    if before:
        before()
    await asyncio.sleep(0.5)
    bridge.request_stop()
    await task


async def test_renamed_vehicle_topics_are_deleted():
    # "first" from an earlier run still sits on the broker; the user renamed it to p4.
    # (The demo account has two cars: p4 gets the first, car1 the second.)
    bridge, pub = make_bridge(vehicles=[{"id": "p4"}])
    await _run_briefly(bridge, lambda: bridge.handle_message("polestar/first/state", "online"))
    assert "first" not in bridge.workers
    for sub in pb.VEHICLE_RETAINED:
        assert (f"first/{sub}", "") in pub.sent, sub
    assert not any(k.startswith("first/") for k in bridge.snapshot), bridge.snapshot
    # Vehicles that are in use are untouched, a late retained message is handled too.
    assert ("p4/state", "") not in pub.sent and ("car1/state", "") not in pub.sent
    bridge.handle_message("polestar/old/state", "offline")
    assert ("old/mode", "") in pub.sent


async def test_stale_ids_deleted_when_account_is_empty():
    @contextlib.asynccontextmanager
    async def no_cars(cfg, path):
        yield []
    bridge, pub = make_bridge(vehicles=[{"id": "polestar4-suv"}])
    bridge.opener = no_cars
    real_load, pb.load_config = pb.load_config, lambda path: bridge.cfg  # the reload after the error
    bridge.handle_message("polestar/car1/state", "offline")
    task = asyncio.create_task(bridge.run())
    await asyncio.sleep(0.3)
    bridge.request_stop()
    await task
    pb.load_config = real_load
    assert ("car1/state", "") in pub.sent and ("car1/mode", "") in pub.sent
    assert ("polestar4-suv/state", "") not in pub.sent
    assert set(bridge.workers) == {"polestar4-suv"}


async def test_unknown_ids_kept_until_vehicles_are_known():
    # Before the account was read (e.g. login failing), nothing is deleted.
    bridge, pub = make_bridge(vehicles=[{"id": "p4"}])
    bridge.handle_message("polestar/car1/state", "online")
    assert ("car1/state", "") not in pub.sent and "car1" in bridge.seen_ids


async def test_guest_vehicle_by_configured_vin():
    # A loan car: the Polestar ID is only a guest, the account list lacks it.
    guest_vin = "LPSVSEDEEML000001"
    bridge, pub = make_bridge(vehicles=[{"id": "leih", "vin": guest_vin}])
    await _run_briefly(bridge)
    t = dict(pub.sent)
    assert t.get("leih/info/vin") == guest_vin, t
    assert ("leih/state", "online") in pub.sent   # offline again after the stop
    listing = {v["id"]: v for v in json.loads(t["vehicles"])}
    assert listing["leih"]["guest"] is True and listing["car1"]["guest"] is False, listing


def test_guest_vehicles_only_for_unknown_vins():
    made = []
    def make(vin):
        made.append(vin)
        return car(vin)
    cars = [car("DEMXA000000000001")]
    entries = pb.clean_vehicles([{"id": "a", "vin": "DEMXA000000000001"}, {"id": "b", "vin": "LPSVSEDEEML000001"},
                                 {"id": "c"}])
    out = pb.add_guest_vehicles(entries, cars, make)
    assert made == ["LPSVSEDEEML000001"] and [c.vin for c in out] == ["DEMXA000000000001", "LPSVSEDEEML000001"]
    assert pb.add_guest_vehicles([], [], make) == []   # nothing configured: still no vehicle


TESTS = [test_command_outcome, test_assign_vehicles, test_clean_and_migrate_config,
         test_demo_run_two_vehicles, test_global_mode_and_single_vehicle_cmd,
         test_command_for_offline_vehicle_is_not_queued, test_refused_command_is_not_ok,
         test_unsupported_slow_section_is_suspended, test_error_cleared_when_online,
         test_picture_published_before_the_car_is_known, test_vehicle_image_url,
         test_retained_values_resent_on_connect, test_renamed_vehicle_topics_are_deleted,
         test_stale_ids_deleted_when_account_is_empty, test_unknown_ids_kept_until_vehicles_are_known,
         test_guest_vehicle_by_configured_vin, test_guest_vehicles_only_for_unknown_vins,
         test_polling_clamped, test_retained_command_ignored, test_charge_commands,
         test_vehicle_topics_subscribed]


def main() -> int:
    import contextlib
    import io
    tests = TESTS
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
