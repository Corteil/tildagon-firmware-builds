"""The keyboard and mouse test pages: what each device sends, drawn as it comes.

They look at the USB reports themselves, so a key shows even if it has no name to send.
No badge imports, so they run on a computer: see tests/.
"""

from . import hid

WHITE, GREY, GREEN = (1, 1, 1), (0.6, 0.6, 0.6), (0.3, 1, 0.4)
IDLE, TRIED, DOWN = (0.25, 0.25, 0.28), (0.1, 0.45, 0.2), (1, 0.85, 0.2)

MODS = ("Left Ctrl", "Left Shift", "Left Alt", "Left logo", "Right Ctrl", "Right Shift", "Right Alt", "Right logo")
LOCKS = {hid.CAPS_KEY: "Caps Lock", hid.SCROLL_KEY: "Scroll Lock", hid.NUM_KEY: "Num Lock"}
MOD = 0xE0  # the modifiers' own numbers start here: they come as bits
UNIT, TOP = 13, -46  # pixels: a key, and the top row


def _rows(layout):
    """The rows of keys, 15 wide, as (number, width); number 0 is a gap."""
    uk = layout == "UK"
    letters = lambda text: [(4 + ord(c) - 97, 1) for c in text]
    return (
        [(0x29, 1)] + [(0x3A + i, 1) for i in range(12)] + [(0x46, 1), (0x48, 1)],
        [(0x35, 1)] + [(0x1E + i, 1) for i in range(10)] + [(0x2D, 1), (0x2E, 1), (0x2A, 2)],
        [(0x2B, 1.5)] + letters("qwertyuiop") + [(0x2F, 1), (0x30, 1), (0x28 if uk else 0x31, 1.5)],
        [(0x39, 1.75)] + letters("asdfghjkl") + [(0x33, 1), (0x34, 1)]
        + ([(0x32, 1), (0x28, 1.25)] if uk else [(0x28, 2.25)]),
        ([(MOD + 1, 1.25), (0x64, 1)] if uk else [(MOD + 1, 2.25)]) + letters("zxcvbnm")
        + [(0x36, 1), (0x37, 1), (0x38, 1), (MOD + 5, 2.75)],
        [(MOD, 1.25), (MOD + 3, 1.25), (MOD + 2, 1.25), (0x2C, 6.25), (MOD + 6, 1.25), (MOD + 7, 1.25), (0x65, 1.25),
         (MOD + 4, 1.25)],
        # Insert to Page Down, the arrows, Scroll Lock and Num Lock; then the number pad
        [(0x49, 1), (0x4A, 1), (0x4B, 1), (0x4C, 1), (0x4D, 1), (0x4E, 1), (0, 1), (0x50, 1), (0x52, 1), (0x51, 1),
         (0x4F, 1), (0, 2), (0x47, 1), (0x53, 1)],
        [(0x59 + i, 1) for i in range(11)] + [(0x54 + i, 0.8) for i in range(5)],
    )


def places(layout):
    """[(number, x, y, width)] of each key on the screen, in pixels."""
    out = []
    for n, row in enumerate(_rows(layout)):
        x = -7.5
        for usage, wide in row:
            if usage:
                left = round(x * UNIT)
                out.append((usage, left, TOP + n * UNIT, round((x + wide) * UNIT) - left - 1))
            x += wide
    return out


def text(ctx, y, size, colour, words):
    ctx.font_size = size
    ctx.rgb(*colour).move_to(0, y).text(words)


def box(ctx, colour, x, y, wide, high):
    ctx.rgb(*colour).rectangle(x, y, wide, high).fill()


class KeyTest:
    title = "Keyboard test"

    def __init__(self):
        self.layout = None
        self.clear()

    def clear(self):
        self.down = {}  # device: the numbers of the keys that are down
        self.tried = set()
        self.last, self.code = "Press the keys", ""
        self.most = 0

    def report(self, i, data, keyboard):
        """A report from keyboard i, which has taken it in already."""
        if len(data) < 3:
            return
        keys = set(k for k in data[2:8] if k)
        if 1 in keys:
            self.last, self.code = "Too many at once", ""
            return
        keys.update(MOD + n for n in range(8) if data[0] >> n & 1)
        for usage in sorted(keys - self.down.get(i, set()), key=lambda k: (k < MOD, k)):  # Shift, then its key
            self.tried.add(usage)
            self.last, self.code = self.name(usage, data[0], keyboard), "key %02X" % usage
        self.down[i] = keys
        self.most = max(self.most, self.held())

    def name(self, usage, mods, keyboard):
        if usage >= MOD:
            return MODS[usage - MOD]
        if usage in LOCKS:
            return LOCKS[usage] + (" on" if keyboard.locks & hid.LOCKS[usage] else " off")
        name, shift = hid.key_name(usage, bool(mods & (hid.LSHIFT | hid.RSHIFT)), keyboard.locks, keyboard.layout)
        if name is None:
            return "No name"
        if len(name) == 1:  # as it would be typed
            return name if shift or not "A" <= name <= "Z" else name.lower()
        return ("Shift+" if shift else "") + name

    def forget(self, i):
        self.down.pop(i, None)

    def held(self):
        return sum(len(keys) for keys in self.down.values())

    def draw(self, ctx, layout):
        if layout != self.layout:
            self.layout, self.places = layout, places(layout)
        # the key by Enter has two numbers, and keyboards differ in which they send
        same = {0x31: 0x32} if layout == "UK" else {0x32: 0x31}
        down = set(same.get(k, k) for keys in self.down.values() for k in keys)
        tried = set(same.get(k, k) for k in self.tried)
        text(ctx, -72, 24 if len(self.last) < 12 else 18, GREEN, self.last)
        for usage, x, y, wide in self.places:
            box(ctx, DOWN if usage in down else TRIED if usage in tried else IDLE, x, y, wide, UNIT - 1)
        words = "%d tried, %d down, most %d" % (len(self.tried), self.held(), self.most)
        text(ctx, 70, 14, WHITE, words)
        text(ctx, 86, 12, GREY, self.code)


class MouseTest:
    title = "Mouse test"
    WIDE, HIGH = 85, 48   # half the pointer's box, in pixels
    STEPS = 2             # of the mouse to a pixel
    BUTTONS = ((1, "Left", -62, 44), (4, "Middle", -16, 32), (2, "Right", 18, 44))  # mask, name, x, width

    def __init__(self):
        self.clear()

    def clear(self):
        self.x = self.y = 0             # the pointer, in the mouse's steps
        self.far_x = self.far_y = 0     # all its movement, whatever the box
        self.wheel = 0
        self.buttons = self.tried = 0
        self.marks = []                 # where it was clicked: (x, y, colour) in pixels
        self.last = "Move, click, turn the wheel"
        self.clicked = None             # when the left button last went down

    def moved(self, dx, dy, wheel, buttons, now):
        """now: a time in ms. buttons: those down on any mouse."""
        self.far_x += dx
        self.far_y += dy
        self.wheel += wheel
        self.x = max(-self.WIDE * self.STEPS, min(self.WIDE * self.STEPS, self.x + dx))
        self.y = max(-self.HIGH * self.STEPS, min(self.HIGH * self.STEPS, self.y + dy))
        if wheel:
            self.last = "Wheel " + ("up" if wheel > 0 else "down")
        for mask, name, _, _ in self.BUTTONS:
            if buttons & mask and not self.buttons & mask:
                self.last = name
                if mask == 1:
                    if self.clicked is not None and 0 <= now - self.clicked < 1000:
                        self.last = "Left again, %d ms" % (now - self.clicked)
                    self.clicked = now
                self.marks = self.marks[-11:] + [(self.x // self.STEPS, self.y // self.STEPS)]
        self.tried |= buttons
        self.buttons = buttons

    def draw(self, ctx, layout):
        for mask, name, x, wide in self.BUTTONS:
            box(ctx, DOWN if self.buttons & mask else TRIED if self.tried & mask else IDLE, x, -84, wide, 22)
        box(ctx, IDLE, -self.WIDE - 4, -self.HIGH - 8, self.WIDE * 2 + 8, self.HIGH * 2 + 8)
        box(ctx, (0, 0, 0), -self.WIDE - 3, -self.HIGH - 7, self.WIDE * 2 + 6, self.HIGH * 2 + 6)
        for x, y in self.marks:
            box(ctx, TRIED, x - 3, y - 7, 6, 6)
        x, y = self.x // self.STEPS, self.y // self.STEPS - 4
        box(ctx, WHITE, x - 7, y, 15, 1)
        box(ctx, WHITE, x, y - 7, 1, 15)
        text(ctx, 60, 15, GREEN, self.last)
        text(ctx, 78, 13, WHITE, "x %d  y %d  wheel %d" % (self.far_x, self.far_y, self.wheel))
