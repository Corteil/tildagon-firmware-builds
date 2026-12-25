"""Test and set up a wired gamepad on the badge's second USB-C port.

Needs the firmware with the usbhost module, and a pad that speaks the Xbox 360 protocol. USB
is on only while this app is at the front: an app that uses the pad reads it itself, and two
would take each other's reports. What Setup finds is saved in the badge's settings as
gamepad_labels, "xbox" or "nintendo", for those apps to read.
"""

import asyncio
import time

import settings
from app import App
from events.input import BUTTON_TYPES, ButtonDownEvent, ButtonUpEvent
from system.eventbus import eventbus

from . import host, pad
from .pages import AMBER, GREEN, GREY, WHITE, ButtonTest, Setup, StickTest, box, disc

try:
    import usbhost
except ImportError:
    usbhost = None
if usbhost and not hasattr(usbhost, "hid_read"):
    usbhost = None  # an earlier build: serial only

RED = (1, 0.4, 0.3)
SETTING = "gamepad_labels"
PAGES = (None, Setup, ButtonTest, StickTest)  # None: the main page
PAD = 3  # usbhost.hid_devices()'s kind
TICK_MS = 10
TRY_MS, TRIES = 2500, 2  # no pad after this long: its power goes off and on again, so many times
PAUSE, GAP = 500, 600  # ms: as the app opens, C and F are ignored until they have been up for PAUSE
HELD = 1000  # ms: with no C or F for this long, its release was missed
AWAY = 3000  # ms without a frame: another app is at the front


class UsbGamepadApp(App):
    def __init__(self):
        super().__init__()
        saved = settings.get(SETTING)
        self.known = saved in pad.LAYOUTS  # set up before
        self.layout = saved if self.known else "xbox"
        self.page = 0
        self.test = None  # the Setup, ButtonTest or StickTest page, while it is shown
        self.pads = {}  # id: Pad
        self.ids = {}  # id: what it calls itself
        self.changes = None
        self.ours = False  # we switched USB on
        self.leds = None
        self.waited = self.tries = 0
        self.error = ""
        self.stuck = False  # the USB host wouldn't stop: starting it again would crash the badge
        self.held_down = {}  # C and F while down: when the badge last sent it. It repeats a held button
        self.updated = self.paused = time.ticks_add(time.ticks_ms(), -2 * GAP)
        eventbus.on(ButtonDownEvent, self._down, self)
        eventbus.on(ButtonUpEvent, self._up, self)

    # ---- the badge's buttons ---------------------------------------------

    def update(self, delta):
        now = time.ticks_ms()
        if time.ticks_diff(now, self.updated) > GAP:  # just come to the front, or USB took long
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
        name = None
        for n in ("CANCEL", "CONFIRM", "LEFT", "RIGHT", "UP", "DOWN"):
            if BUTTON_TYPES[n] in event.button:
                name = n
                break
        if name is None or name in ("CANCEL", "CONFIRM") and self._repeated(name):
            return
        setup = self.test if isinstance(self.test, Setup) else None
        if name == "CANCEL":
            if setup and setup.wanted:
                setup.cancel()
                return
            self.switch(False)
            self.show_page(0)
            self.minimise()
        elif name in ("LEFT", "RIGHT"):
            if usbhost:
                self.show_page((self.page + (1 if name == "RIGHT" else -1)) % len(PAGES))
        elif name in ("UP", "DOWN"):
            if setup and not setup.wanted:
                self.save("xbox" if self.layout == "nintendo" else "nintendo")
        elif self.test is None or not self.on():
            self.switch(not self.on())
        elif self.pads:
            if setup:
                setup.cancel() if setup.wanted else setup.start()
            else:
                self.test.clear()

    def show_page(self, n):
        self.page = n
        self.test = PAGES[n]() if PAGES[n] else None

    def save(self, layout):
        self.layout, self.known = layout, True
        if isinstance(self.test, Setup):
            self.test.note = "Saved"
        settings.set(SETTING, layout)
        try:
            settings.save()
        except OSError as e:
            self.error = "Not saved: %s" % e
            if isinstance(self.test, Setup):
                self.test.note = self.error[:26]

    # ---- the screen ------------------------------------------------------

    def draw(self, ctx):
        ctx.save()
        ctx.rgb(0, 0, 0).rectangle(-120, -120, 240, 240).fill()
        ctx.text_align, ctx.text_baseline = ctx.CENTER, ctx.MIDDLE
        if self.test is None:
            self.draw_logo(ctx)
        elif self.pads:
            self.test.draw(ctx, self.layout)
        for words, y, size, colour in self.lines():
            ctx.font_size = size
            ctx.rgb(*colour).move_to(0, y).text(words)
        ctx.restore()

    def draw_logo(self, ctx):
        """Green: plugged in. Amber: on, waiting for it. Grey: off."""
        colour = RED if usbhost is None or self.error else GREEN if self.pads else AMBER if self.on() else GREY
        box(ctx, colour, -36, -70, 72, 30)
        disc(ctx, colour, -36, -52, 18)
        disc(ctx, colour, 36, -52, 18)
        box(ctx, (0, 0, 0), -44, -57, 16, 4)
        box(ctx, (0, 0, 0), -38, -63, 4, 16)
        for x, y in ((36, -61), (28, -53), (44, -53), (36, -45)):
            disc(ctx, (0, 0, 0), x, y, 3)

    def lines(self):
        if self.test:
            out = [(self.test.title, -99, 13, GREY)]
            if not self.on():
                out += [("USB is off", -10, 22, WHITE), ("" if self.stuck else "C: switch it on", 16, 17, GREY)]
                if self.error:
                    out.append((self.error[:28], 42, 15, RED))
            elif not self.pads:
                out.append(("Plug in a gamepad", 0, 20, WHITE))
            elif not isinstance(self.test, Setup):
                out.append(("C: clear", 102, 12, GREY))
            elif self.test.wanted:
                out.append(("C: stop", 90, 13, GREY))
            if isinstance(self.test, Setup) and not self.test.wanted and self.pads:
                out += [("C: find out", 80, 13, WHITE), ("Up/down: change it", 96, 13, GREY)]
            return out
        out = [("USB gamepad", -95, 18, (0.8, 0.85, 1.0))]
        if usbhost is None:
            return out + [("Needs the badge firmware", 8, 17, RED), ("with the usbhost module", 30, 17, RED),
                          ("F: leave", 92, 14, GREY)]
        if self.error:
            for i in range(0, min(len(self.error), 84), 28):
                out.append((self.error[i:i + 28], -10 + i // 28 * 18, 15, RED))
        elif self.on():
            if self.pads:
                out.append(("Gamepad connected", -12, 19, GREEN))
                out.append((", ".join(self.ids.values()), 9, 13, GREY))
                out.append((("Nintendo" if self.layout == "nintendo" else "Xbox") + " letters", 29, 15, WHITE)
                           if self.known else ("Next: Setup, on the right", 29, 15, AMBER))
            elif self.tries or self.waited < TRY_MS:
                out.append(("Looking for a gamepad", -8, 18, WHITE))
            else:
                out += [("No gamepad found", -12, 19, WHITE), ("It must be wired, Xbox 360 type.", 9, 13, GREY),
                        ("Some have a switch: try X", 25, 13, GREY)]
        elif usbhost.active():
            out += [("USB is in use", -8, 19, WHITE), ("Switch it off in the app", 13, 14, GREY),
                    ("that uses it: USB keyboard?", 29, 14, GREY)]
        else:
            out += [("USB is off", -8, 20, WHITE), ("While on, the computer on", 13, 13, GREY),
                    ("the other port is cut off", 28, 13, GREY)]
        if not self.stuck and (self.on() or not usbhost.active()):
            out.append(("C: switch " + ("off" if self.on() else "on"), 54, 15, WHITE))
        out.append(("Left/right: setup, tests", 74, 13, GREY))
        out.append(("F: leave", 92, 13, GREY))
        return out

    # ---- on and off ------------------------------------------------------

    def on(self):
        return usbhost is not None and self.ours and usbhost.active()

    def switch(self, on):
        if usbhost is None or self.stuck or on == self.on() or on and usbhost.active():
            return
        self.error = ""
        self.forget()
        if on:
            self.leds = host.steady_leds(True)
            self.tries, self.waited = TRIES, 0
            try:
                host.start(usbhost)
                self.ours = True
            except OSError as e:
                self.error = str(e)
                self.restore_leds()
        else:
            self.stop()

    def stop(self):
        self.ours = False
        self.restore_leds()
        try:
            usbhost.stop()
        except OSError as e:
            self.error = str(e)
            self.stuck = True

    def restore_leds(self):
        if self.leds is not None:
            host.steady_leds(False, self.leds)
            self.leds = None

    def forget(self):
        self.pads, self.ids, self.changes = {}, {}, None
        if isinstance(self.test, Setup):
            self.test.cancel()

    # ---- all the time ----------------------------------------------------

    async def background_task(self):
        while True:
            if self.on():
                try:
                    self.poll(TICK_MS)
                except Exception as e:
                    self.error = "%s: %s" % (type(e).__name__, e)
                if time.ticks_diff(time.ticks_ms(), self.updated) > AWAY:
                    self.switch(False)
                await asyncio.sleep_ms(TICK_MS)
            else:
                if self.ours:  # another app switched it off
                    self.ours = False
                    self.forget()
                    self.restore_leds()
                await asyncio.sleep_ms(200)

    def poll(self, ms):
        changes = usbhost.hid_changes()
        if changes != self.changes:
            found = {d[0]: d for d in usbhost.hid_devices() if d[1] == PAD}
            self.ids = {i: "%04x:%04x" % (d[2], d[3]) for i, d in found.items()}
            self.pads = {i: self.pads.get(i) or pad.Pad() for i in found}
            if not found and isinstance(self.test, Setup):
                self.test.cancel()
            self.changes = changes  # after it: if that failed, look again
        for _ in range(64):  # enough for all that can be waiting
            got = usbhost.hid_read()
            if got is None:
                break
            p = self.pads.get(got[0])
            if p is None:
                continue
            new = p.report(got[1])
            if isinstance(self.test, Setup):
                for control in new:
                    layout = self.test.pressed(control)
                    if layout:
                        self.save(layout)
            elif self.test:
                self.test.seen(p, new)
        if self.pads:
            self.waited = 0
            self.tries = TRIES
        else:
            self.waited += ms
            if self.waited >= TRY_MS and self.tries:
                self.tries -= 1
                self.waited = 0
                if not usbhost.connected() and not usbhost.hid_devices():
                    self.again()

    def again(self):
        """No pad yet: its power off and on."""
        try:
            usbhost.stop()
        except OSError as e:
            self.error, self.stuck, self.ours = str(e), True, False
            self.restore_leds()
            return
        try:
            host.start(usbhost)
            self.changes = None
        except OSError as e:
            self.error, self.ours = str(e), False
            self.restore_leds()


__app_export__ = UsbGamepadApp
