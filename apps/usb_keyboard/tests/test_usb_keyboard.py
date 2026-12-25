"""python3 tests/test_usb_keyboard.py: the app on a computer, with stand-ins for the badge.

It also runs on MicroPython for Linux (micropython tests/test_usb_keyboard.py).
"""

import sys
import time

if not hasattr(time, "ticks_ms"):  # not MicroPython
    time.ticks_ms = lambda: int(time.time() * 1000)

HERE = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
sys.path.insert(0, HERE + "/..")
sys.path.insert(0, HERE + "/../..")

import hid


class Module:
    pass


def module(name, **what):
    m = Module()
    m.__name__ = name
    for k, v in what.items():
        setattr(m, k, v)
    sys.modules[name] = m
    if "." in name:
        setattr(sys.modules[name.rsplit(".", 1)[0]], name.rsplit(".", 1)[1], m)
    return m


class Button:
    def __init__(self, name, group, parent=None):
        self.name, self.group, self.parent = name, group, parent

    def __contains__(self, other):
        return other is self or (self.parent is not None and other in self.parent)

    def find_parent_in_group(self, group):
        if self.group == group:
            return self
        return self.parent.find_parent_in_group(group) if self.parent else None


class Down:
    def __init__(self, button):
        self.button = button


class Up(Down):
    pass


class MouseEvent:
    def __init__(self, dx, dy, wheel, buttons):
        self.what = (dx, dy, wheel, buttons)


class App:
    def __init__(self):
        pass

    def minimise(self):
        self.gone = True


class Bus:
    def __init__(self):
        self.sent = []

    def on(self, *args):
        pass

    def emit(self, event):
        self.sent.append(event)

    def take(self):
        out = []
        for e in self.sent:
            if isinstance(e, MouseEvent):
                out.append(e.what)
            else:
                out.append(("-" if isinstance(e, Up) else "+") + e.button.name)
        self.sent = []
        return out


class UsbHost:
    def __init__(self):
        self.running, self.n, self.devs, self.waiting, self.leds = False, 0, [], [], []

    def active(self):
        return self.running

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def hid_changes(self):
        return self.n

    def hid_devices(self):
        return list(self.devs)

    def hid_read(self):
        return self.waiting.pop(0) if self.waiting else None

    def hid_leds(self, i, bits):
        self.leds.append((i, bits))

    def plug(self, *dev):
        self.devs.append(dev)
        self.n += 1

    def unplug(self, i):
        self.devs = [d for d in self.devs if d[0] != i]
        self.n += 1


SYSTEM = {n: Button(n, "System") for n in ("CONFIRM", "CANCEL", "UP", "DOWN", "LEFT", "RIGHT")}
KEYS = {n: Button(n, "Keyboard") for n in list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!\"#") +
        ["SPACE", "SHIFT", "CTRL", "ALT"]}
KEYS["ENTER"] = Button("ENTER", "Keyboard", SYSTEM["CONFIRM"])
bus, usb, store = Bus(), UsbHost(), {}
module("settings", get=store.get, set=store.__setitem__, save=lambda: None)
module("events")
module("events.input", BUTTON_TYPES=SYSTEM, Button=Button, ButtonDownEvent=Down, ButtonUpEvent=Up)
module("events.keyboard", KEYBOARD_BUTTONS=KEYS)
module("events.mouse", MouseEvent=MouseEvent)
module("system")
module("system.eventbus", eventbus=bus)
module("usbhost", active=usb.active, start=usb.start, stop=usb.stop, hid_changes=usb.hid_changes,
       hid_devices=usb.hid_devices, hid_read=usb.hid_read, hid_leds=usb.hid_leds)
module("app", App=App)
from usb_keyboard.app import OPTIONS as options_list, UsbKeyboardApp
from usb_keyboard import app as app_module, testing

# A common wheel mouse: 3 buttons and padding, then X, Y and the wheel, a byte each
MOUSE = bytes([5, 1, 9, 2, 0xA1, 1, 9, 1, 0xA1, 0, 5, 9, 0x19, 1, 0x29, 3, 0x15, 0, 0x25, 1, 0x95, 3, 0x75, 1, 0x81, 2,
               0x95, 1, 0x75, 5, 0x81, 1, 5, 1, 9, 0x30, 9, 0x31, 9, 0x38, 0x15, 0x81, 0x25, 0x7F, 0x75, 8, 0x95, 3,
               0x81, 6, 0xC0, 0xC0])
# Report 2 of several, 5 buttons, 12-bit X and Y
WIDE = bytes([5, 1, 9, 2, 0xA1, 1, 0x85, 2, 9, 1, 0xA1, 0, 5, 9, 0x19, 1, 0x29, 5, 0x15, 0, 0x25, 1, 0x95, 5, 0x75, 1,
              0x81, 2, 0x95, 1, 0x75, 3, 0x81, 3, 5, 1, 9, 0x30, 9, 0x31, 0x16, 1, 0xF8, 0x26, 0xFF, 7, 0x75, 12,
              0x95, 2, 0x81, 6, 9, 0x38, 0x15, 0x81, 0x25, 0x7F, 0x75, 8, 0x95, 1, 0x81, 6, 0xC0, 0xC0,
              0x05, 0x0C, 0x09, 1, 0xA1, 1, 0x85, 3, 0x75, 16, 0x95, 1, 0x19, 0, 0x2A, 0x3C, 2, 0x81, 0, 0xC0])


def keys(mods, *usages):
    return bytes([mods, 0] + list(usages) + [0] * (6 - len(usages)))


def typed(kb, *reports):
    return [("+" if d else "-") + n + ("^" if s else "") for r in reports for n, d, s in kb.report(r)]


def test_letters_and_shift():
    kb = hid.Keyboard()
    assert typed(kb, keys(0, 4), keys(0)) == ["+A", "-A"]
    assert typed(kb, keys(2), keys(2, 4), keys(0, 4), keys(0)) == ["+LSHIFT", "+A^", "-LSHIFT", "-A"]
    assert typed(kb, keys(0, 4), keys(0, 4, 5), keys(0, 5), keys(0)) == ["+A", "+B", "-A", "-B"]


def test_shifted_symbol_lets_go_of_itself():
    kb = hid.Keyboard()  # Shift up first must not leave the ! down
    assert typed(kb, keys(2, 0x1E), keys(0, 0x1E), keys(0)) == ["+LSHIFT", "+!", "-LSHIFT", "-!"]


def test_layouts():
    uk, us = [{n: hid.key_name(n, True, 0, l)[0] for n in range(0x1E, 0x39)} for l in hid.LAYOUTS]
    assert (uk[0x1F], uk[0x20], uk[0x34], uk[0x32]) == ('"', "£", "@", "~")
    assert (us[0x1F], us[0x20], us[0x34], us[0x31]) == ("@", "#", '"', "|")
    assert hid.key_name(0x32)[0] == "#" and hid.key_name(0x64)[0] == "\\"
    for layout in hid.LAYOUTS:  # every symbol of ASCII can be typed
        got = {hid.key_name(u, s, 0, layout)[0] for u in range(256) for s in (False, True)}
        for code in range(33, 127):
            if not 97 <= code <= 122:
                assert chr(code) in got, (layout, chr(code))


def test_locks_and_pad():
    kb = hid.Keyboard()
    assert typed(kb, keys(0, 0x59), keys(0)) == ["+END", "-END"]
    assert typed(kb, keys(0, 0x53), keys(0), keys(0, 0x59), keys(0)) == ["+1", "-1"] and kb.locks == hid.NUM
    typed(kb, keys(0, 0x39), keys(0))
    assert kb.locks == hid.NUM | hid.CAPS
    assert typed(kb, keys(0, 4), keys(0), keys(0, 0x1E), keys(0)) == ["+A^", "-A", "+1", "-1"]
    assert typed(kb, keys(2, 4))[1] == "+A"


def test_ctrl_takes_no_notice_of_caps_lock():
    kb = hid.Keyboard()
    typed(kb, keys(0, 0x39), keys(0))
    for ctrl in (hid.LCTRL, hid.RCTRL):
        assert typed(kb, keys(ctrl), keys(ctrl, 0x1D), keys(0)) == ["+LCTRL", "+Z", "-Z", "-LCTRL"]
        assert typed(kb, keys(ctrl | 2), keys(ctrl | 2, 0x1D), keys(0))[2] == "+Z^"
    assert typed(kb, keys(0, 0x1D), keys(0)) == ["+Z^", "-Z"]  # and without Ctrl, a capital


def test_named_keys_and_modifiers():
    kb = hid.Keyboard()
    assert typed(kb, keys(1), keys(0x11), keys(0x10), keys(0)) == ["+LCTRL", "-LCTRL"]  # either Ctrl
    assert typed(kb, keys(8), keys(0)) == ["+SOLDERPARTY", "-SOLDERPARTY"]
    assert typed(kb, keys(0, 0x4A), keys(0, 0x4D), keys(0, 0x4C), keys(0)) == [
        "+HOME", "-HOME", "+END", "-END", "+DELETE", "-DELETE"]
    assert typed(kb, keys(2, 0x50))[1] == "+LEFT^"


def test_too_many_keys_and_short_reports():
    kb = hid.Keyboard()
    typed(kb, keys(0, 4))
    assert typed(kb, keys(0, 1, 1, 1, 1, 1, 1), b"", b"\0") == []
    assert [n for n, d, s in kb.release()] == ["A"]


def test_mouse():
    m = hid.Mouse(MOUSE)
    m.report(bytes([1, 5, 0xFB, 1]))
    m.report(bytes([1, 5, 0xFB, 0]))
    assert m.buttons == 1 and m.take() == (10, -10, 1) and m.take() == (0, 0, 0)
    m.report(b"")
    m.report(b"\x02")  # too short: no movement
    assert m.buttons == 2 and m.take() == (0, 0, 0)


def test_wide_mouse_with_report_ids():
    m = hid.Mouse(WIDE)
    m.report(bytes([2, 4, 0xFE, 0x3F, 0x00, 0xFF]))  # x -2, y 3, wheel -1
    assert m.buttons == 4 and m.take() == (-2, 3, -1)
    m.report(bytes([3, 0xE9, 0]))  # a volume key
    assert m.buttons == 4 and m.take() == (0, 0, 0)


def test_odd_descriptors():
    for desc in (b"", b"\x81", b"\xfe", b"\xff" * 40, MOUSE[:30], bytes(range(256))):
        m = hid.Mouse(desc)
        m.report(bytes([1, 2, 3, 4]))
        m.take()
    assert hid.Mouse(b"").reports is hid._BOOT


class Clock:
    """The app's time: now is moved on by the tests."""
    now = 10000

    def ticks_ms(self):
        return self.now

    def ticks_add(self, a, b):
        return a + b

    def ticks_diff(self, a, b):
        return a - b


clock = app_module.time = Clock()


def wait(app, ms):
    for _ in range(ms // 50):
        clock.now += 50
        app.update(50)


def tap(app, which):
    wait(app, 100)
    app._down(Down(which))
    app._up(Up(which))


def start():
    usb.__init__()
    bus.take()
    app = UsbKeyboardApp()
    app.update(0)
    wait(app, 600)
    app.switch(True)
    usb.plug(1, 1, 0x04D9, 6, b"")
    usb.plug(2, 2, 0x093A, 0x2510, MOUSE)
    app.poll(10)
    return app


def test_app_keyboard():
    app = start()
    assert usb.leds == [(1, 0)] and len(app.devices) == 2
    usb.waiting = [(1, keys(2, 4)), (1, keys(0)), (9, keys(0, 5))]
    app.poll(10)
    assert bus.take() == ["+LSHIFT", "+SHIFT", "+A", "-SHIFT", "-A", "-LSHIFT"]
    usb.waiting = [(1, keys(0, 0x39))]
    app.poll(10)
    assert usb.leds[-1] == (1, hid.CAPS)


def test_app_unplugged_or_off_lets_go():
    app = start()
    usb.waiting = [(1, keys(0, 4)), (2, bytes([1, 0, 0, 0]))]
    app.poll(10)
    bus.take()
    usb.unplug(1)
    app.poll(10)
    assert bus.take() == ["-A"]
    app.switch(False)
    assert "-CLICK" in bus.take() and not usb.running and not app.devices


def test_app_mouse():
    app = start()
    usb.waiting = [(2, bytes([1, 0, 0, 0])), (2, bytes([0, 0, 0, 0]))]  # quicker than a look
    app.poll(10)
    assert [e for e in bus.take() if isinstance(e, str)] == ["+CLICK", "-CLICK"]
    usb.waiting = [(2, bytes([0, 9, 0, 0])), (2, bytes([1, 0, 0, 0])), (2, bytes([0, 0, 0, 0]))]
    app.poll(10)
    assert bus.take()[:2] == [(9, 0, 0, 1), "+CLICK"]  # moved first
    usb.waiting = [(2, bytes([0, 1, 1, 0]))] * 10
    app.move_ms = 0
    app.poll(10)
    assert bus.take() == [(10, 10, 0, 0)]
    usb.waiting = [(2, bytes([0, 1, 0, 0]))]
    app.poll(10)
    assert bus.take() == []  # not yet
    app.poll(10), app.poll(10)
    assert bus.take() == [(1, 0, 0, 0)]


def test_app_wheel():
    app = start()
    usb.waiting = [(2, bytes([0, 0, 0, 0xFE]))]
    app.poll(10)
    out = bus.take()
    assert out == [(0, 0, -2, 0), "+WHEELDOWN"], out
    for _ in range(6):
        app.poll(10)
    assert bus.take() == []  # held long enough to be seen
    for _ in range(40):
        app.poll(10)
    assert bus.take() == ["-WHEELDOWN", "+WHEELDOWN", "-WHEELDOWN"]


def test_app_page():
    app = start()
    tap(app, KEYS["ENTER"])
    tap(app, Button("CLICK", "Mouse", SYSTEM["CONFIRM"]))
    assert usb.running
    words = drawn(app).words
    assert "1 keyboard, 1 mouse" in words and "C: switch off" in words
    left, right = [Button(n, "Joystick", SYSTEM[n]) for n in ("LEFT", "RIGHT")]
    seen = []
    for which in (right, right, right, right, left, left, left, left):
        tap(app, which)
        seen.append(app.lines()[0][0])
        drawn(app)
    assert seen == ["Options", "Keyboard test", "Mouse test", "USB keyboard",
                    "Mouse test", "Keyboard test", "Options", "USB keyboard"]
    tap(app, Button("C", "TwentyTwentySix", SYSTEM["CONFIRM"]))
    assert not usb.running and "C: switch on" in drawn(app).words
    app.switch(True)
    assert "On, plug something in" in drawn(app).words
    app.error = "No USB: " * 10
    drawn(app)


def test_logo_colours():
    app = start()
    got = []
    real, app_module.logo.draw = app_module.logo.draw, lambda ctx, *colours: got.append(colours)
    drawn(app)
    usb.unplug(2)
    app.poll(10)
    drawn(app)
    app.switch(False)
    drawn(app)
    app_module.logo.draw = real
    (k, m, _), (k2, m2, _), (k3, m3, crossed) = got
    assert k == m == k2 and m2 != k and k3 == m3 and k3 not in (k, m2) and crossed is None


UP, DOWN, C, F, LEFT, RIGHT = [Button(n, "TwentyTwentySix", SYSTEM[s]) for n, s in
                               (("A", "UP"), ("D", "DOWN"), ("C", "CONFIRM"), ("F", "CANCEL"), ("E", "LEFT"),
                                ("B", "RIGHT"))]


def push(app, *buttons):
    for which in buttons:
        tap(app, which)


class Ctx:
    """Keeps the words, and the boxes as (colour, x, y, width, height)."""
    CENTER, MIDDLE, LEFT, RIGHT = "center", "middle", "left", "right"

    def __init__(self):
        self.x = 0
        self.words, self.boxes, self.colour, self.y = [], [], None, 0

    def rgb(self, *colour):
        self.colour = colour
        return self

    def move_to(self, x, y):
        self.x, self.y = x, y
        return self

    def text(self, words):
        wide = len(words) * self.font_size * 0.25 if self.text_align == self.CENTER else abs(self.x)
        assert wide ** 2 + self.y ** 2 < 120 ** 2, words
        self.words.append(words)
        return self

    def rectangle(self, *box):
        self.boxes.append((self.colour,) + box)
        return self

    def __getattr__(self, name):
        return lambda *a: self


def drawn(app):
    ctx = Ctx()
    app.draw(ctx)
    for colour, x, y, wide, high in ctx.boxes[1:]:  # all on the round screen
        for cx in (x, x + wide):
            for cy in (y, y + high):
                assert cx * cx + cy * cy < 120 ** 2, (x, y, wide, high)
    return ctx


def coloured(app, colour):
    return sum(1 for b in drawn(app).boxes if b[0] == colour)


def test_keys_are_all_on_the_page():
    for layout, other in (("UK", 0x31), ("US", 0x32)):
        spots = testing.places(layout)
        shown = {p[0] for p in spots}
        named = {u for u in range(4, 0x66) if hid.key_name(u, False, hid.NUM, layout)[0] or u in hid.LOCKS}
        assert named - shown == ({other} if layout == "UK" else {other, 0x64}), (layout, named - shown)
        assert {testing.MOD + n for n in range(8)} <= shown
        taken = sorted((y, x, x + w) for u, x, y, w in spots)
        assert all(a[0] != b[0] or a[2] < b[1] for a, b in zip(taken, taken[1:]))  # none overlap


def test_keyboard_page():
    app = start()
    push(app, RIGHT, RIGHT)
    assert isinstance(app.test, testing.KeyTest) and "Press the keys" in drawn(app).words
    bus.take()
    usb.waiting = [(1, keys(0, 4))]
    app.poll(10)
    assert bus.take() == ["+A"]  # still sent
    assert "a" in drawn(app).words and coloured(app, testing.DOWN) == 1
    usb.waiting = [(1, keys(0x20, 0x1F, 5))]
    app.poll(10)
    assert app.test.held() == 3 and app.test.most == 3 and app.test.last == '"'
    assert coloured(app, testing.DOWN) == 3 and coloured(app, testing.TRIED) == 1
    for data, want in ((keys(0), '"'), (keys(2), "Left Shift"), (keys(2, 0x1F), '"'), (keys(2), '"'),
                       (keys(0, 0x39), "Caps Lock on"), (keys(0), "Caps Lock on"), (keys(0, 5), "B"), (keys(0), "B"),
                       (keys(0, 0x39), "Caps Lock off"), (keys(0, 0x87), "No name"), (keys(0, 0x3B), "F2"),
                       (keys(0, 1, 1, 1, 1, 1, 1), "Too many at once"), (keys(0, 0x28), "ENTER")):
        usb.waiting = [(1, data)]
        app.poll(10)
        assert app.test.last == want, (app.test.last, want)
        drawn(app)
    assert coloured(app, testing.DOWN) == 2  # Enter's two parts, in the UK layout
    for which in (KEYS["ENTER"], Button("ESCAPE", "Keyboard", SYSTEM["CANCEL"]), Button("UP", "Keyboard", SYSTEM["UP"])):
        tap(app, which)
        assert isinstance(app.test, testing.KeyTest) and app.test.tried  # those are being tried
    app.set_option("layout", "US")
    assert coloured(app, testing.DOWN) == 1
    app.set_option("layout", "UK")
    usb.unplug(1)
    app.poll(10)
    assert app.test.held() == 0 and "Plug in a keyboard" in drawn(app).words
    tap(app, C)
    assert usb.running and not app.test.tried
    push(app, F)
    assert app.test is None and app.page == 0 and usb.running


def test_mouse_page():
    app = start()
    push(app, LEFT)
    page = app.test
    assert isinstance(page, testing.MouseTest)
    usb.waiting = [(2, bytes([0, 20, 0xF6, 1]))]
    app.move_ms = 0
    app.poll(10)
    assert (page.far_x, page.far_y, page.wheel, page.last) == (20, -10, 1, "Wheel up")
    for down, want in ((1, "Left"), (0, "Left"), (2, "Right"), (6, "Middle"), (0, "Middle")):
        usb.waiting = [(2, bytes([down, 0, 0, 0]))]
        app.poll(10)
        assert page.last == want and page.buttons == down, page.last
        assert coloured(app, testing.DOWN) == bin(down).count("1")
    assert page.tried == 7 and page.marks == [(10, -5)] * 3
    page.moved(0, 0, 0, 1, 5000), page.moved(0, 0, 0, 0, 5050), page.moved(0, 0, 0, 1, 5230)
    assert page.last == "Left again, 230 ms"
    for d in (-3000, 6000):  # it stays in its box; the count goes on
        page.moved(d, d, 0, 0, 6000)
        drawn(app)
    assert (page.far_x, page.x) == (3020, 170)
    tap(app, C)
    assert usb.running and (page.far_x, page.tried, page.marks) == (0, 0, [])
    push(app, RIGHT)
    assert app.test is None


def test_options():
    store.clear()
    app = start()
    push(app, RIGHT, UP, DOWN)
    assert "Options" in drawn(app).words and not app.editing
    push(app, C)
    assert app.editing and usb.running
    push(app, RIGHT)
    assert app.options["layout"] == "US" == store["usb_keyboard_layout"] == app.devices[1].layout
    push(app, LEFT, DOWN, RIGHT)  # Num Lock
    assert app.options["layout"] == "UK" and app.devices[1].locks == hid.NUM and usb.leds[-1] == (1, hid.NUM)
    app.devices[1].locks |= hid.CAPS
    push(app, RIGHT)
    assert app.devices[1].locks == hid.CAPS
    push(app, UP, UP)
    assert app.picked == 4 and "normal" in drawn(app).words
    push(app, RIGHT, F)
    assert not app.editing and app.page == 1  # F only ends the editing
    push(app, C, DOWN, RIGHT, C, LEFT)
    assert app.page == 0
    app = UsbKeyboardApp()  # saved
    assert (app.options["wheel"], app.options["numlock"]) == ("reversed", "on")
    app.look()
    assert app.devices[1].locks == hid.NUM
    for name, label, choices, first in options_list:
        assert first in choices
        for choice in choices:
            app.options[name] = choice
            app.page = 1
            drawn(app)
    store["usb_keyboard_speed"] = "fast"  # nonsense saved
    assert UsbKeyboardApp().options["speed"] == "100%"
    store.clear()


def test_mouse_options():
    store.clear()
    app = start()
    bus.take()

    def send(*reports):
        app.move_ms = 0
        usb.waiting = [(2, bytes(r)) for r in reports]
        app.poll(10)
        return bus.take()
    app.set_option("hand", "left")
    assert send([1, 0, 0, 0], [0, 0, 0, 0]) == [(0, 0, 0, 2), "+RCLICK", (0, 0, 0, 0), "-RCLICK"]
    assert send([2, 0, 0, 0], [6, 0, 0, 0], [0, 0, 0, 0])[:2] == [(0, 0, 0, 1), "+CLICK"]
    app.set_option("wheel", "reversed")
    assert send([0, 0, 0, 1])[0] == (0, 0, -1, 0)
    for _ in range(20):
        app.poll(10)
    bus.take()
    for speed, want in (("50%", 50), ("75%", 75), ("300%", 300)):
        app.set_option("speed", speed)
        for one in (1, 0xFF):  # one step at a time: none are lost, either way
            app.part_x = app.part_y = 0
            got = sum(e[0] for _ in range(100) for e in send([0, one, 0, 0]))
            assert got == (want if one == 1 else -want), (speed, got)
    app.set_option("speed", "50%")
    app.part_x = 0
    assert send([0, 1, 0, 0]) == []  # nothing to say yet
    store.clear()


def test_pages_with_usb_off():
    app = start()
    app.switch(False)
    push(app, RIGHT, RIGHT)
    assert "USB is off" in drawn(app).words
    tap(app, C)
    assert usb.running and isinstance(app.test, testing.KeyTest)
    drawn(app)


def hold(app, which, ms=6000):
    app._down(Down(which))
    for _ in range(ms // 300):
        wait(app, 300)
        app._down(Down(which))


def test_a_held_c_switches_once():
    app = start()
    hold(app, C)
    assert not usb.running
    app._up(Up(C))
    tap(app, C)
    assert usb.running
    push(app, RIGHT, C)
    hold(app, F)
    assert not app.editing and app.page == 1  # it only ended the editing


def test_opening_with_a_long_c():
    usb.__init__()
    app = UsbKeyboardApp()
    hold(app, C)
    assert not usb.running
    wait(app, 600)
    tap(app, C)
    assert usb.running
    app._down(Down(C))  # its release goes to another app
    clock.now += 5000
    hold(app, C)
    wait(app, 600)
    tap(app, C)
    assert usb.running  # off, then on


def test_a_slow_stop():
    app = start()
    real = usb.stop

    def slow():
        clock.now += 3000
        real()

    app_module.usbhost.stop = slow
    try:
        hold(app, C)
    finally:
        app_module.usbhost.stop = real
    assert not usb.running


def test_a_stop_that_fails():
    app = start()

    def stop():
        usb.running = False
        raise OSError("USB host did not stop (259): reset the badge")

    real, app_module.usbhost.stop = app_module.usbhost.stop, stop
    try:
        tap(app, C)
    finally:
        app_module.usbhost.stop = real
    tap(app, C)
    assert not usb.running and "reset the badge" in app.error
    words = drawn(app).words
    assert not [w for w in words if w.startswith("C: switch")]


def test_options_that_cannot_be_saved():
    app = start()

    def full():
        raise OSError(28)

    settings = app_module.settings
    real, settings.save = settings.save, full
    try:
        app.set_option("layout", "US")
    finally:
        settings.save = real
        store.clear()
    assert app.devices[1].layout == "US"
    push(app, RIGHT)
    app.editing = True
    assert [w for w in drawn(app).words if w.startswith("Not saved")]


def test_switched_off_by_another_app():
    app = start()
    usb.waiting = [(1, keys(0, 4))]
    app.poll(10)
    bus.take()
    usb.running = False

    class Enough(Exception):
        pass

    def sleep_ms(ms):
        raise Enough

    real = app_module.asyncio
    app_module.asyncio = Module()
    app_module.asyncio.sleep_ms = sleep_ms
    try:
        app.background_task().send(None)
    except Enough:
        pass
    finally:
        app_module.asyncio = real
    assert bus.take() == ["-A"] and not app.devices


def test_another_apps_usb_is_left_alone():
    usb.__init__()
    app = UsbKeyboardApp()
    usb.running = True      # a game with its gamepad
    usb.plug(3, 3, 1, 1, b"")
    assert not app.on()
    app.switch(True)
    assert app.error and not app.on() and usb.running


def test_a_gamepad_is_not_a_mouse():
    app = start()
    usb.plug(3, 3, 1, 1, b"")
    app.poll(10)
    assert 3 not in app.devices


def test_a_look_that_fails_is_tried_again():
    app = start()
    usb.plug(3, 1, 1, 1, b"")
    real = usb.hid_devices

    def full():
        raise MemoryError

    app_module.usbhost.hid_devices = full
    try:
        app.poll(10)
    except MemoryError:
        pass
    app_module.usbhost.hid_devices = real
    app.poll(10)
    assert 3 in app.devices


def test_a_field_of_no_size():
    m = hid.Mouse(MOUSE.replace(b"\x75\x08", b"\x75\x00"))
    m.report(bytes([1, 2, 3, 4]))
    assert m.reports is hid._BOOT and m.dx == 2


for _name, _test in sorted(globals().copy().items()):
    if _name.startswith("test_"):
        _test()
        print("ok", _name)
print("ALL OK")
