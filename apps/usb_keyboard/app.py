"""USB keyboard and mouse on the badge's second USB-C port.

Needs the firmware with the usbhost module. The keys are sent as the Keyboard
Hexpansion sends them, so apps that take that keyboard take this one.
"""

import asyncio
import time

import settings
from app import App
from events.input import BUTTON_TYPES, Button, ButtonDownEvent, ButtonUpEvent
from events.keyboard import KEYBOARD_BUTTONS
from system.eventbus import eventbus

from . import hid, logo
from .testing import KeyTest, MouseTest

try:
    import usbhost
except ImportError:
    usbhost = None
if usbhost and not hasattr(usbhost, "hid_read"):
    usbhost = None  # an earlier build: serial only
try:
    from events.mouse import MouseEvent
except ImportError:
    MouseEvent = None

# (name, what the page calls it, choices, the first time); saved as usb_keyboard_<name>
OPTIONS = (("layout", "Layout", hid.LAYOUTS, "UK"),
           ("numlock", "Num Lock", ("off", "on"), "off"),
           ("speed", "Mouse speed", ("50%", "75%", "100%", "150%", "200%", "300%"), "100%"),
           ("hand", "Mouse hand", ("right", "left"), "right"),
           ("wheel", "Wheel", ("normal", "reversed"), "normal"))
PAGES = ("main", "options", "keyboard", "mouse")
KEYBOARD, MOUSE = 1, 2
TICK_MS = 10
WHEEL_MS = 60  # a notch is a press this long, so apps that look once a frame see it
MAX_NOTCHES = 5
PAUSE, GAP = 500, 600  # ms: as the app opens, C and F are ignored until they have been up for PAUSE
HELD = 1000  # ms: with no C or F for this long, its release was missed
MOVE_MS = 30  # movement is sent this often at most; clicks at once

_buttons = {"LCTRL": Button("LCTRL", "Keyboard", KEYBOARD_BUTTONS.get("CTRL"))}
# Clicks and the wheel work menus, as the badge's own buttons do
CLICKS = ((1, Button("CLICK", "Mouse", BUTTON_TYPES["CONFIRM"])),
          (2, Button("RCLICK", "Mouse", BUTTON_TYPES["CANCEL"])))
WHEEL_UP = Button("WHEELUP", "Mouse", BUTTON_TYPES["UP"])
WHEEL_DOWN = Button("WHEELDOWN", "Mouse", BUTTON_TYPES["DOWN"])


def button(name):
    found = KEYBOARD_BUTTONS.get(name) or _buttons.get(name)
    if found is None:
        found = _buttons[name] = Button(name, "Keyboard")
    return found


def press(which, down):
    eventbus.emit((ButtonDownEvent if down else ButtonUpEvent)(button=which))


class UsbKeyboardApp(App):
    def __init__(self):
        super().__init__()
        self.options = {}
        for name, _, choices, first in OPTIONS:
            value = settings.get("usb_keyboard_" + name)
            self.options[name] = value if value in choices else first
        self.page = 0
        self.editing = False
        self.picked = 0  # the option being edited
        self.devices = {}  # id: Keyboard or Mouse
        self.changes = None
        self.lights = {}
        self.clicked = {}
        self.notches = 0
        self.notch = None  # the wheel button that is down
        self.notch_ms = 0
        self.move_ms = 0
        self.part_x = self.part_y = 0  # hundredths of a step not sent yet, when the speed isn't 100%
        self.held = 0  # the mouse buttons last sent
        self.last = ""
        self.error = ""
        self.test = None  # the KeyTest or MouseTest page, while it is shown
        self.ours = False  # this app switched USB on
        self.stuck = False  # the USB host wouldn't stop: starting it again would crash the badge
        self.held_down = {}  # C and F while down: when the badge last sent it. It repeats a held button
        self.updated = self.paused = time.ticks_add(time.ticks_ms(), -2 * GAP)
        eventbus.on(ButtonDownEvent, self._down, self)
        eventbus.on(ButtonUpEvent, self._up, self)

    # ---- the page --------------------------------------------------------

    def update(self, delta):
        now = time.ticks_ms()
        if time.ticks_diff(now, self.updated) > GAP:  # just come to the front, or USB took long to stop
            self.paused = now
            self.held_down = {}
        self.updated = now
        return True

    def _repeated(self, name):
        """Is this C or F the badge repeating a held one, or left from opening the app?"""
        now = time.ticks_ms()
        if time.ticks_diff(now, self.updated) > GAP or time.ticks_diff(now, self.paused) < PAUSE:
            self.paused = now
            return True
        last = self.held_down.get(name)
        self.held_down[name] = now
        return last is not None and time.ticks_diff(now, last) < HELD

    def _up(self, event):
        for name in ("CANCEL", "CONFIRM"):
            if BUTTON_TYPES[name] in event.button:
                self.held_down.pop(name, None)

    def _down(self, event):
        # The badge's own buttons only: Enter or a click here is someone trying the
        # keyboard or mouse out, and mustn't switch them off.
        which = event.button
        if which.find_parent_in_group("Keyboard") or which.find_parent_in_group("Mouse"):
            return
        name = None
        for n in ("CANCEL", "CONFIRM", "LEFT", "RIGHT", "UP", "DOWN"):
            if BUTTON_TYPES[n] in which:
                name = n
                break
        if name in ("CANCEL", "CONFIRM") and self._repeated(name):
            return
        step = {"LEFT": -1, "RIGHT": 1, "UP": -1, "DOWN": 1}.get(name)
        if self.editing:
            if name in ("CANCEL", "CONFIRM"):
                self.editing = False
            elif name in ("UP", "DOWN"):
                self.picked = (self.picked + step) % len(OPTIONS)
            elif step:
                option, _, choices, _ = OPTIONS[self.picked]
                self.set_option(option, choices[(choices.index(self.options[option]) + step) % len(choices)])
        elif name == "CANCEL":
            self.show_page(0)
            self.minimise()
        elif name in ("LEFT", "RIGHT"):
            if usbhost:
                self.show_page((self.page + step) % len(PAGES))
        elif name == "CONFIRM":
            if PAGES[self.page] == "options":
                self.editing, self.picked = True, 0
                self.error = self.error if self.stuck else ""
            elif self.test and self.on():
                self.test.clear()
            else:
                self.switch(not self.on())

    def show_page(self, n):
        self.page = n
        self.test = {"keyboard": KeyTest, "mouse": MouseTest}.get(PAGES[n], lambda: None)()

    def draw(self, ctx):
        ctx.save()
        ctx.rgb(0, 0, 0).rectangle(-120, -120, 240, 240).fill()
        ctx.text_align, ctx.text_baseline = ctx.CENTER, ctx.MIDDLE
        if self.test and self.ready():
            self.test.draw(ctx, self.options["layout"])
        elif PAGES[self.page] == "options":
            self.draw_options(ctx)
        elif not self.test:
            self.draw_logo(ctx)
        for text, y, size, colour in self.lines():
            ctx.font_size = size
            ctx.rgb(*colour).move_to(0, y).text(text)
        ctx.restore()

    def draw_logo(self, ctx):
        """Green: plugged in. Amber: on, waiting for it. Grey: off."""
        green, amber, grey, red = (0.0, 0.85, 0.3), (1.0, 0.75, 0.0), (0.5, 0.5, 0.55), (0.93, 0.14, 0.0)
        colours = [green if any(isinstance(d, kind) for d in self.devices.values()) else amber
                   for kind in (hid.Keyboard, hid.Mouse)] if self.on() else [grey, grey]
        logo.draw(ctx, colours[0], colours[1], red if usbhost is None or self.error else None)

    def draw_options(self, ctx):
        """As the HDMI manager's settings are drawn and worked."""
        y = -52
        for n, (name, label, _, _) in enumerate(OPTIONS):
            picked = self.editing and n == self.picked
            if picked:
                ctx.rgb(0.16, 0.26, 0.42).rectangle(-94, y - 11, 188, 22).fill()
            ctx.font_size = 16
            ctx.text_align = ctx.LEFT
            ctx.rgb(0.65, 0.8, 1.0).move_to(-86, y).text(label)
            ctx.text_align = ctx.RIGHT
            ctx.rgb(*((1.0, 0.95, 0.4) if picked else (0.92, 0.92, 0.92))).move_to(86, y).text(self.options[name])
            y += 24
        ctx.text_align = ctx.CENTER

    def ready(self):
        """Is there something for the test page to test?"""
        kind = hid.Keyboard if isinstance(self.test, KeyTest) else hid.Mouse
        return self.on() and any(isinstance(d, kind) for d in self.devices.values())

    def lines(self):
        white, grey, green, red = (1, 1, 1), (0.6, 0.6, 0.6), (0.3, 1, 0.4), (1, 0.4, 0.3)
        if PAGES[self.page] == "options":
            out = [("Options", -84, 20, white)]
            if self.editing:
                return out + [("Up/down: pick", 68, 14, grey), ("Left/right: change", 84, 14, grey),
                              (self.error[:22] or "C: done", 100, 14, red if self.error else grey)]
            return out + [("C: change them", 74, 14, grey), ("Left/right: pages", 92, 14, grey)]
        if self.test:
            out = [(self.test.title, -99, 13, grey)]
            if self.ready():
                out.append(("C: clear", 101, 12, grey))
            if not self.on():
                out += [("USB is off", -10, 22, white), ("" if self.stuck else "C: switch it on", 16, 17, grey)]
                if self.error:
                    out.append((self.error[:28], 42, 15, red))
            elif not self.ready():
                out.append(("Plug in a " + ("keyboard" if isinstance(self.test, KeyTest) else "mouse"), 0, 20, white))
            return out
        out = [("USB keyboard", -95, 18, (0.8, 0.85, 1.0))]
        if usbhost is None:
            return out + [("Needs the badge firmware", 8, 17, red), ("with the usbhost module", 30, 17, red),
                          ("F: leave", 92, 14, grey)]
        if self.error:
            for i in range(0, min(len(self.error), 84), 28):
                out.append((self.error[i:i + 28], 0 + i // 28 * 18, 15, red))
        elif self.on():
            keyboards = sum(1 for d in self.devices.values() if isinstance(d, hid.Keyboard))
            mice = len(self.devices) - keyboards
            if self.devices:
                words = "%d keyboard%s, %d %s" % (keyboards, "" if keyboards == 1 else "s", mice,
                                                  "mouse" if mice == 1 else "mice")
            else:
                words = "On, plug something in"
            out.append((words, 2, 17, white))
            out.append((self.last, 28, 20, green))
        else:
            out.append(("USB is off", 0, 20, white))
            out.append(("While on, the computer on", 21, 13, grey))
            out.append(("the other port is cut off", 36, 13, grey))
        if not self.stuck:
            out.append(("C: switch " + ("off" if self.on() else "on"), 58, 15, white))
        out.append(("Left/right: options, tests", 76, 13, grey))
        out.append(("F: leave, it stays on" if self.on() else "F: leave", 93, 13, grey))
        return out

    # ---- on and off ------------------------------------------------------

    def on(self):
        """Did this app switch it on? If another did, what arrives is that app's to read."""
        return usbhost is not None and self.ours and usbhost.active()

    def switch(self, on):
        if usbhost is None or self.stuck:
            return
        if on and usbhost.active():
            self.error = "Another app is using USB"
            return
        self.error = ""
        try:
            if on:
                self.changes = None
                usbhost.start()
                self.ours = True
            else:
                self.let_go()
                self.ours = False
                usbhost.stop()
        except OSError as e:
            self.error = str(e)
            self.stuck = not on

    def set_option(self, name, value):
        self.options[name] = value
        for i, device in self.devices.items():
            if isinstance(device, hid.Keyboard):
                if name == "layout":
                    device.layout = value
                elif name == "numlock":
                    device.locks = device.locks & ~hid.NUM | (hid.NUM if value == "on" else 0)
                    self.light(i, device)
        settings.set("usb_keyboard_" + name, value)
        try:
            settings.save()
        except OSError as e:  # from here it would stop the app, and the keyboard with it
            self.error = "Not saved: %s" % e

    # ---- all the time ----------------------------------------------------

    async def background_task(self):
        while True:
            if self.on():
                try:
                    self.poll(TICK_MS)
                except Exception as e:  # one odd report must not lose the keyboard
                    self.error = "%s: %s" % (type(e).__name__, e)
                await asyncio.sleep_ms(TICK_MS)
            else:
                self.ours = False
                if self.devices or self.notch:  # another app switched it off
                    self.let_go()
                await asyncio.sleep_ms(200)

    def poll(self, ms):
        changes = usbhost.hid_changes()
        if changes != self.changes:
            self.look()
            self.changes = changes  # after it: if that failed, look again
        for _ in range(64):  # enough for all that can be waiting
            got = usbhost.hid_read()
            if got is None:
                break
            device = self.devices.get(got[0])
            if isinstance(device, hid.Keyboard):
                self.keys(device.report(got[1]))
                if isinstance(self.test, KeyTest):
                    self.test.report(got[0], got[1], device)
                self.light(got[0], device)
            elif device:
                buttons = device.buttons
                device.report(got[1])
                if device.buttons != buttons:
                    self.moved(device)  # so that a quick click isn't lost between two looks
        self.move_ms -= ms
        if self.move_ms <= 0:
            for device in self.devices.values():
                if isinstance(device, hid.Mouse) and (device.dx or device.dy or device.wheel):
                    self.moved(device)
                    self.move_ms = MOVE_MS
        self.turn(ms)

    def look(self):
        """Devices have come or gone."""
        found = {d[0]: d for d in usbhost.hid_devices()}
        for i in [i for i in self.devices if i not in found]:
            self.forget(i)
        for i, d in found.items():
            if i not in self.devices:
                if d[1] == KEYBOARD:
                    device = self.devices[i] = hid.Keyboard(self.options["layout"])
                    if self.options["numlock"] == "on":
                        device.locks = hid.NUM
                    self.light(i, device)
                elif d[1] == MOUSE:  # (a gamepad isn't for this app)
                    self.devices[i] = hid.Mouse(d[4])

    def forget(self, i):
        device = self.devices.pop(i)
        self.lights.pop(i, None)
        if isinstance(device, hid.Keyboard):
            self.keys(device.release())
            if isinstance(self.test, KeyTest):
                self.test.forget(i)
        else:
            device.buttons = 0
            self.moved(device)

    def let_go(self):
        for i in list(self.devices):
            self.forget(i)
        self.notches = 0
        if self.notch:
            press(self.notch, False)
            self.notch = None

    def light(self, i, keyboard):
        if self.lights.get(i) != keyboard.locks:
            self.lights[i] = keyboard.locks
            usbhost.hid_leds(i, keyboard.locks)

    def keys(self, changes):
        for name, down, shift in changes:
            if down and shift:
                press(button("SHIFT"), True)
            press(button(name), down)
            if down and shift:
                press(button("SHIFT"), False)
            if down:
                self.last = ("Shift+" if shift else "") + name

    def moved(self, mouse):
        dx, dy, wheel = mouse.take()
        speed = int(self.options["speed"][:-1])
        dx, self.part_x = divmod(dx * speed + self.part_x, 100)
        dy, self.part_y = divmod(dy * speed + self.part_y, 100)
        if self.options["wheel"] == "reversed":
            wheel = -wheel
        buttons = 0
        for d in self.devices.values():
            buttons |= d.buttons if isinstance(d, hid.Mouse) else 0
        if self.options["hand"] == "left":
            buttons = buttons & 4 | (buttons & 1) << 1 | (buttons & 2) >> 1
        if MouseEvent and (dx or dy or wheel or buttons != self.held):  # before a click: it lands where the mouse went
            eventbus.emit(MouseEvent(dx, dy, wheel, buttons))
        self.held = buttons
        if isinstance(self.test, MouseTest):
            self.test.moved(dx, dy, wheel, buttons, time.ticks_ms())
        for mask, which in CLICKS:
            down = bool(buttons & mask)
            if down != self.clicked.get(mask, False):
                self.clicked[mask] = down
                press(which, down)
        self.notches = max(-MAX_NOTCHES, min(MAX_NOTCHES, self.notches + wheel))
        self.last = "Mouse %d" % buttons if buttons else "Mouse"

    def turn(self, ms):
        """The wheel, a notch at a time: a press, then as long let go."""
        if self.notch_ms > 0:
            self.notch_ms -= ms
            return
        if self.notch:
            press(self.notch, False)
            self.notch = None
            self.notch_ms = WHEEL_MS
        elif self.notches:
            self.notch = WHEEL_UP if self.notches > 0 else WHEEL_DOWN
            self.notches -= 1 if self.notches > 0 else -1
            press(self.notch, True)
            self.notch_ms = WHEEL_MS


__app_export__ = UsbKeyboardApp
