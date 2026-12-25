"""python3 tests/test_usb_gamepad.py: the app on a computer, with stand-ins for the badge."""

import asyncio
import os
import struct
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE + "/../..")
clock = [100000]
time.ticks_ms = lambda: clock[0]
time.ticks_add = lambda a, b: a + b
time.ticks_diff = lambda a, b: a - b
time.sleep_ms = lambda ms: clock.__setitem__(0, clock[0] + ms)


def module(name, **what):
    m = types.ModuleType(name)
    m.__dict__.update(what)
    sys.modules[name] = m
    return m


class Event:
    def __init__(self, button):
        self.button = button


class Down(Event):
    pass


class Up(Event):
    pass


class App:
    gone = False

    def minimise(self):
        self.gone = True


class Bus:
    def on(self, *args):
        pass


class UsbHost(types.ModuleType):
    def __init__(self):
        super().__init__("usbhost")
        self.reset()

    def reset(self):
        self.running, self.n, self.devs, self.waiting, self.starts, self.fail = False, 0, [], [], 0, False

    def active(self):
        return self.running

    def start(self):
        assert not self.running
        self.running = True
        self.starts += 1

    def stop(self):
        if self.fail:
            raise OSError("USB host busy")
        self.running = False

    def connected(self):
        return False

    def hid_changes(self):
        return self.n

    def hid_devices(self):
        return list(self.devs)

    def hid_read(self):
        return self.waiting.pop(0) if self.waiting else None

    def plug(self, i, kind=3):
        self.devs.append((i, kind, 0x45E, 0x28E, b""))
        self.n += 1


NAMES = ("CONFIRM", "CANCEL", "UP", "DOWN", "LEFT", "RIGHT")
usb, store, saves = UsbHost(), {}, []
sys.modules["usbhost"] = usb
module("settings", get=store.get, set=store.__setitem__, save=lambda: saves.append(1))
module("events")
module("events.input", BUTTON_TYPES={n: n for n in NAMES}, ButtonDownEvent=Down, ButtonUpEvent=Up)
module("system")
module("system.eventbus", eventbus=Bus())
module("app", App=App)
from usb_gamepad import app as app_module, pad, pages  # noqa: E402

BIT = {b: 1 << i for i, b in enumerate(pad.BITS) if b}


def report(*down, lt=0, rt=0, sticks=(0, 0, 0, 0)):
    return struct.pack("<BBHBBhhhh6x", 0, 20, sum(BIT[b] for b in down), lt, rt, *sticks)


def start(on=True, pad_in=True):
    usb.reset()
    store.clear()
    app = app_module.UsbGamepadApp()
    app.update(0)
    clock[0] += 550
    app.update(0)
    if on:
        press(app, "CONFIRM")
        assert app.on()
    if pad_in:
        usb.plug(7)
        app.poll(10)
        assert list(app.pads) == [7]
    return app


def press(app, name):
    clock[0] += 50
    app.update(0)
    app._down(Down((name,)))
    app._up(Up((name,)))


def pad_press(app, *names):
    for n in names:
        usb.waiting += [(7, report(n)), (7, report())]
        app.poll(10)


def go(app, kind):
    while not isinstance(app.test, kind):
        press(app, "RIGHT")


def words(app):
    return " ".join(line[0] for line in app.lines())


def test_reports():
    p = pad.Pad()
    assert len(report()) == 20 and len(pad.CONTROLS) == 17
    for name in BIT:
        assert p.report(report(name)) == [name]
    assert p.report(report(lt=255, rt=20, sticks=(32767, -32768, -1000, 0))) == ["lt"]
    assert p.sticks == (100, -100, -3, 0) and p.triggers == (255, 20)
    assert p.report(b"\0\x14") == [] and p.report(b"") == []


def test_names():
    assert [pad.name(b, "xbox") for b in ("south", "east", "west", "north")] == list("ABXY")
    assert [pad.name(b, "nintendo") for b in ("south", "east", "west", "north")] == list("BAYX")
    for b in pad.CONTROLS:
        assert pad.name(b, "xbox")


def test_setup_nintendo_and_xbox():
    for asked, layout in ((("east", "south"), "nintendo"), (("south", "east"), "xbox")):
        app = start()
        assert "Next: Setup" in words(app)
        go(app, pages.Setup)
        press(app, "CONFIRM")
        assert app.test.wanted == "A"
        pad_press(app, "north")
        assert app.test.wanted == "A" and app.test.note
        pad_press(app, asked[0])
        assert app.test.wanted == "B" and "gamepad_labels" not in store
        before = len(saves)
        pad_press(app, asked[1])
        assert store["gamepad_labels"] == app.layout == layout and len(saves) == before + 1
        assert app.test.wanted is None and app.test.note == "Saved"
        assert app_module.UsbGamepadApp().layout == layout


def test_setup_same_button_twice_starts_again():
    app = start()
    go(app, pages.Setup)
    press(app, "CONFIRM")
    pad_press(app, "east", "east")
    assert app.test.wanted == "A" and app.test.note and "gamepad_labels" not in store


def test_setup_stops():
    app = start()
    go(app, pages.Setup)
    press(app, "CONFIRM")
    press(app, "CANCEL")        # F stops the question, and doesn't leave
    assert app.test.wanted is None and not app.gone and app.on()
    press(app, "CONFIRM")
    usb.devs, usb.n = [], usb.n + 1
    app.poll(10)
    assert app.test.wanted is None and "Plug in" in words(app)


def test_setup_by_hand():
    app = start()
    go(app, pages.Setup)
    press(app, "UP")
    assert store["gamepad_labels"] == "nintendo"
    press(app, "DOWN")
    assert store["gamepad_labels"] == "xbox"


def test_a_bad_setting():
    store["gamepad_labels"] = 5
    app = app_module.UsbGamepadApp()
    assert app.layout == "xbox" and not app.known


def test_buttons_page():
    app = start()
    go(app, pages.ButtonTest)
    pad_press(app, "south", "south", "lb")
    assert app.test.tried == {"south", "lb"} and app.test.last == "lb" and app.test.times == 1
    pad_press(app, "lb")
    assert app.test.times == 2
    press(app, "CONFIRM")
    assert not app.test.tried and app.on()


def test_quick_tap_is_seen():
    app = start()
    go(app, pages.ButtonTest)
    usb.waiting = [(7, report("start")), (7, report())]     # both between two looks
    app.poll(10)
    assert "start" in app.test.tried and not app.pads[7].down


def test_sticks_page():
    app = start()
    go(app, pages.StickTest)
    for x, y in ((-32768, -32768), (32767, 32767), (0, 0)):
        usb.waiting.append((7, report(sticks=(x, y, 0, 0))))
    app.poll(10)
    assert app.test.been[0] == {(0, 9), (9, 0), (5, 5)}


def test_leaving_switches_usb_off():
    app = start()
    press(app, "CANCEL")
    assert app.gone and not usb.running and not app.pads


def test_put_behind_switches_usb_off():
    app = start()
    real = asyncio.sleep
    asyncio.sleep_ms = lambda ms: real(0)
    clock[0] += 5000    # no frame for 5 s

    async def a_while():
        task = asyncio.ensure_future(app.background_task())
        for _ in range(5):
            await real(0)
        task.cancel()
    asyncio.run(a_while())
    assert not usb.running and not app.on()


def test_another_apps_usb_is_left_alone():
    usb.reset()
    app = start(on=False, pad_in=False)
    usb.running = True
    assert "in use" in words(app)
    press(app, "CONFIRM")
    assert not app.on() and usb.starts == 0
    press(app, "CANCEL")
    assert usb.running and app.gone


def test_no_pad_tries_again_then_says_so():
    app = start(pad_in=False)
    assert "Looking" in words(app)
    for _ in range(800):
        app.poll(10)
    assert usb.starts == 1 + app_module.TRIES and "No gamepad found" in words(app)
    usb.plug(7)
    app.poll(10)
    assert "connected" in words(app)


def test_keyboard_is_not_a_pad():
    app = start(pad_in=False)
    usb.plug(3, kind=1)
    usb.waiting = [(3, b"\0" * 8)]
    app.poll(10)
    assert not app.pads


def test_usb_wont_stop():
    app = start()
    usb.fail = True
    press(app, "CONFIRM")
    assert app.stuck and not app.on() and "busy" in words(app)
    press(app, "CONFIRM")
    assert usb.starts == 1


def test_no_module():
    app = start(on=False, pad_in=False)
    app_module.usbhost = None
    try:
        assert "Needs the badge firmware" in words(app)
        for n in NAMES:
            press(app, n)
    finally:
        app_module.usbhost = usb


def test_leaving_the_menu_does_not_switch_on():
    usb.reset()
    app = app_module.UsbGamepadApp()
    app.update(0)
    app._down(Down(("CONFIRM",)))       # the press that opened the app
    assert not usb.running


if __name__ == "__main__":
    for _name, _test in sorted(globals().copy().items()):
        if _name.startswith("test_"):
            _test()
            print("ok", _name)
    print("ALL OK")
