"""What a gamepad's report says. No badge imports, so it runs on a computer: see tests/.

A report is 20 bytes, as the Xbox 360 pad sends it: 0, 20, buttons (2), triggers (2),
sticks (4 numbers of 2 bytes). The face buttons are named by their place, as the pad sends
them, whatever is printed on them: "south" is an Xbox pad's A and a Nintendo pad's B.
"""

import struct

BITS = ("up", "down", "left", "right", "start", "back", "lstick", "rstick",
        "lb", "rb", "guide", None, "south", "east", "west", "north")
CONTROLS = tuple(b for b in BITS if b) + ("lt", "rt")
LAYOUTS = ("xbox", "nintendo")
_FACE = {"xbox": {"south": "A", "east": "B", "west": "X", "north": "Y"},
         "nintendo": {"south": "B", "east": "A", "west": "Y", "north": "X"}}
_NAMES = {"up": "Up", "down": "Down", "left": "Left", "right": "Right", "start": "Start", "back": "Back",
          "guide": "Guide", "lstick": "Left stick", "rstick": "Right stick", "lb": "Left shoulder",
          "rb": "Right shoulder", "lt": "Left trigger", "rt": "Right trigger"}
PULLED = 64  # of 255: a trigger this far in counts as pressed


def name(control, layout):
    return _FACE[layout].get(control) or _NAMES[control]


class Pad:
    def __init__(self):
        self.down = set()
        self.triggers = (0, 0)       # 0 to 255: left, right
        self.sticks = (0, 0, 0, 0)   # -100 to 100: left x, y, right x, y; up is positive
        self.last = b""

    def report(self, data):
        """Take a report in. The controls that have just been pressed."""
        if len(data) < 14 or data == self.last:
            return []
        self.last = data
        buttons, lt, rt, lx, ly, rx, ry = struct.unpack("<HBBhhhh", data[2:14])
        down = set(b for i, b in enumerate(BITS) if b and buttons >> i & 1)
        if lt >= PULLED:
            down.add("lt")
        if rt >= PULLED:
            down.add("rt")
        new = [c for c in CONTROLS if c in down and c not in self.down]
        self.down = down
        self.triggers = (lt, rt)
        self.sticks = tuple(max(-100, int(v * 100 / 32767)) for v in (lx, ly, rx, ry))
        return new
