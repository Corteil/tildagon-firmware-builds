"""What USB keyboards and mice say, turned into key names and movements.

No badge imports, so it runs on a computer: see tests/. The reports come from the
firmware's usbhost module; app.py turns the results into events.
"""

LAYOUTS = ("UK", "US")
NUM, CAPS, SCROLL = 1, 2, 4  # the lights, and the locks that go with them

LCTRL, LSHIFT, LALT, LLOGO, RCTRL, RSHIFT, RALT, RLOGO = 1, 2, 4, 8, 16, 32, 64, 128
# Modifier keys as the Keyboard Hexpansion's driver names them. SHIFT is not here:
# the firmware's text dialog takes it as "the next letter is a capital", so it is
# sent only round a shifted letter. The logo key is that keyboard's SOLDERPARTY.
MODIFIERS = ((LCTRL | RCTRL, "LCTRL"), (LSHIFT, "LSHIFT"), (RSHIFT, "RSHIFT"),
             (LALT | RALT, "ALT"), (LLOGO | RLOGO, "SOLDERPARTY"))

NAMES = {0x28: "ENTER", 0x29: "ESCAPE", 0x2A: "BACKSPACE", 0x2B: "TAB", 0x2C: "SPACE",
         0x46: "PRINT", 0x48: "PAUSE", 0x49: "INSERT", 0x4A: "HOME", 0x4B: "PAGEUP", 0x4C: "DELETE",
         0x4D: "END", 0x4E: "PAGEDOWN", 0x4F: "RIGHT", 0x50: "LEFT", 0x51: "DOWN", 0x52: "UP",
         0x54: "/", 0x55: "*", 0x56: "-", 0x57: "+", 0x58: "ENTER", 0x65: "MENU"}
for _i in range(12):
    NAMES[0x3A + _i] = "F%d" % (_i + 1)

# The number pad, 0x59 to 0x63: with Num Lock, and without
PAD_NUM = "1234567890."
PAD_NAV = ("END", "DOWN", "PAGEDOWN", "LEFT", None, "RIGHT", "HOME", "UP", "PAGEUP", "INSERT", "DELETE")

# Plain and shifted, from usage 0x1E on
_ROW = "1234567890", {"UK": '!"£$%^&*()', "US": "!@#$%^&*()"}
_SYMBOLS = {  # usage: (plain, shifted)
    "US": {0x2D: "-_", 0x2E: "=+", 0x2F: "[{", 0x30: "]}", 0x31: "\\|", 0x32: "\\|", 0x33: ";:", 0x34: "'\"",
           0x35: "`~", 0x36: ",<", 0x37: ".>", 0x38: "/?", 0x64: "\\|"},
}
_SYMBOLS["UK"] = dict(_SYMBOLS["US"])
_SYMBOLS["UK"].update({0x31: "#~", 0x32: "#~", 0x34: "'@", 0x35: "`¬", 0x64: "\\|"})

CAPS_KEY, SCROLL_KEY, NUM_KEY = 0x39, 0x47, 0x53
LOCKS = {CAPS_KEY: CAPS, SCROLL_KEY: SCROLL, NUM_KEY: NUM}


def key_name(usage, shift=False, locks=0, layout="UK"):
    """(name, whether SHIFT goes with it) of a key, or (None, False)."""
    if 0x04 <= usage <= 0x1D:
        return chr(ord("A") + usage - 0x04), shift != bool(locks & CAPS)
    if 0x1E <= usage <= 0x27:
        return (_ROW[1][layout] if shift else _ROW[0])[usage - 0x1E], False
    pair = _SYMBOLS[layout].get(usage)
    if pair:
        return pair[1 if shift else 0], False
    if 0x59 <= usage <= 0x63:
        if locks & NUM:
            return PAD_NUM[usage - 0x59], False
        return PAD_NAV[usage - 0x59], shift
    name = NAMES.get(usage)
    return name, shift and name is not None


class Keyboard:
    """One keyboard. report() and release() give a list of (name, down, shift)."""

    def __init__(self, layout="UK"):
        self.layout = layout
        self.locks = 0  # Num Lock off: with it on, the Raspberry Pi keyboard turns letters into a number pad
        self.mods = 0
        self.down = {}  # usage: the name sent, so the same one is let go of whatever Shift does meanwhile

    def report(self, data):
        """The 8-byte boot report: modifiers, nothing, then up to six keys that are down."""
        if len(data) < 3:
            return []
        keys = [k for k in data[2:8] if k]
        if 1 in keys:
            return []  # too many keys at once: the keyboard can't tell which
        out = [(name, False, False) for name in self._let_go(keys)]
        mods = data[0]
        for mask, name in MODIFIERS:
            if bool(mods & mask) != bool(self.mods & mask):
                out.append((name, bool(mods & mask), False))
        self.mods = mods
        locks = self.locks & ~CAPS if mods & (LCTRL | RCTRL) else self.locks  # Ctrl+Z isn't Ctrl+Shift+Z
        for usage in keys:
            if usage in self.down:
                continue
            if usage in LOCKS:
                self.locks ^= LOCKS[usage]
                self.down[usage] = None
                continue
            name, shift = key_name(usage, bool(mods & (LSHIFT | RSHIFT)), locks, self.layout)
            self.down[usage] = name
            if name:
                out.append((name, True, shift))
        return out

    def _let_go(self, keys):
        gone = [usage for usage in self.down if usage not in keys]
        names = [self.down.pop(usage) for usage in gone]
        return [n for n in names if n and n not in self.down.values()]  # both Enters down: not yet

    def release(self):
        """Everything up: the keyboard was unplugged, or USB switched off."""
        return self.report(bytes(8))


# ---- mice ----------------------------------------------------------------

_X, _Y, _WHEEL, _BUTTON = 0x10030, 0x10031, 0x10038, 0x90000


def parse(desc):
    """The fields of a mouse's report descriptor: {report id: {what: (bit, size)}}.

    The report id is 0 when it uses none, and then isn't in the reports.
    """
    reports, stack = {}, []
    page = size = count = report = 0
    usages, low = [], None
    bits = {}
    i = 0
    while i < len(desc):
        head = desc[i]
        if head == 0xFE:  # a long item: none are defined
            i += 3 + (desc[i + 1] if i + 1 < len(desc) else 0)
            continue
        n = (0, 1, 2, 4)[head & 3]
        value = 0
        for k in range(n):
            value |= (desc[i + 1 + k] if i + 1 + k < len(desc) else 0) << (8 * k)
        i += 1 + n
        tag = head & 0xFC
        if tag == 0x04:
            page = value
        elif tag == 0x74:
            size = value
        elif tag == 0x94:
            count = value
        elif tag == 0x84:
            report = value
        elif tag == 0xA4:
            stack.append((page, size, count, report))
        elif tag == 0xB4 and stack:
            page, size, count, report = stack.pop()
        elif tag == 0x08:
            usages.append(value if n == 4 else page << 16 | value)
        elif tag == 0x18:
            low = value if n == 4 else page << 16 | value
        elif tag == 0x28 and low is not None:
            high = value if n == 4 else page << 16 | value
            usages.extend(range(low, min(high, low + 63) + 1))
            low = None
        elif tag == 0x80:  # input
            at = bits.get(report, 0)
            if not value & 1 and usages and count <= 64 and 0 < size <= 32:  # not padding
                fields = reports.setdefault(report, {})
                for k in range(count):
                    usage = usages[min(k, len(usages) - 1)]
                    if usage in (_X, _Y, _WHEEL) or _BUTTON < usage <= _BUTTON + 3:
                        fields.setdefault(usage, (at + k * size, size))
            bits[report] = at + size * count
        if tag in (0x80, 0x90, 0xB0, 0xA0, 0xC0):  # a main item ends the local ones
            usages, low = [], None
    return reports


def field(data, bit, size, signed=True):
    """A number at a bit position; 0 if the report is too short for it."""
    if bit + size > len(data) * 8:
        return 0
    value = 0
    for k in range(bit // 8, (bit + size + 7) // 8):
        value |= data[k] << (8 * (k - bit // 8))
    value = value >> (bit % 8) & ((1 << size) - 1)
    if signed and value >> (size - 1):
        value -= 1 << size
    return value


# Used when the descriptor makes no sense: the boot mouse, with the wheel most have
_BOOT = {0: {_BUTTON + 1: (0, 1), _BUTTON + 2: (1, 1), _BUTTON + 3: (2, 1),
             _X: (8, 8), _Y: (16, 8), _WHEEL: (24, 8)}}


class Mouse:
    """One mouse: add up its reports, then take() what it has done."""

    def __init__(self, desc=b""):
        reports = parse(desc)
        self.reports = {k: v for k, v in reports.items() if _X in v and _Y in v} or _BOOT
        self.numbered = 0 not in self.reports
        self.dx = self.dy = self.wheel = self.buttons = 0

    def report(self, data):
        if not data:
            return
        fields = self.reports.get(data[0] if self.numbered else 0)
        if not fields:
            return
        if self.numbered:
            data = data[1:]
        self.dx += self._get(data, fields, _X)
        self.dy += self._get(data, fields, _Y)
        self.wheel += self._get(data, fields, _WHEEL)
        self.buttons = 0
        for k in range(3):
            at = fields.get(_BUTTON + 1 + k)
            if at and field(data, at[0], at[1], False):
                self.buttons |= 1 << k

    def _get(self, data, fields, what):
        at = fields.get(what)
        return field(data, at[0], at[1]) if at else 0

    def take(self):
        got = self.dx, self.dy, self.wheel
        self.dx = self.dy = self.wheel = 0
        return got
