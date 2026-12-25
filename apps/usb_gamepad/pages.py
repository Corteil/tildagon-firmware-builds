"""The setup and test pages. No badge imports, so they run on a computer: see tests/."""

import math

from . import pad

WHITE, GREY, GREEN, AMBER = (1, 1, 1), (0.6, 0.6, 0.6), (0.3, 1, 0.4), (1, 0.75, 0)
IDLE, TRIED, DOWN = (0.25, 0.25, 0.28), (0.1, 0.45, 0.2), (1, 0.85, 0.2)
BLACK = (0, 0, 0)
DEAD = 12  # a stick this little off centre is ignored by Ace: HDMI: drift under it doesn't matter


def text(ctx, x, y, size, colour, words):
    ctx.font_size = size
    ctx.rgb(*colour).move_to(x, y).text(words)


def box(ctx, colour, x, y, wide, high):
    ctx.rgb(*colour).rectangle(x, y, wide, high).fill()


def disc(ctx, colour, x, y, r):
    ctx.begin_path()
    ctx.rgb(*colour).arc(x, y, r, 0, 2 * math.pi, False).fill()


class Setup:
    """Which letters are printed where: the pad can't say, so the player shows it A, then B."""
    title = "Setup"
    WHERE = {"xbox": "A at the bottom, B on the right", "nintendo": "A on the right, B at the bottom"}
    ASKED = {"south": "xbox", "east": "nintendo"}  # where A was found

    def __init__(self):
        self.wanted = None  # "A" or "B" while asking
        self.found = None
        self.note = ""

    def start(self):
        self.wanted, self.found, self.note = "A", None, ""

    def cancel(self):
        self.wanted, self.note = None, ""

    def pressed(self, control):
        """A control went down. The layout, once A and B have both been shown."""
        if self.wanted == "A":
            if control in self.ASKED:
                self.found, self.wanted, self.note = self.ASKED[control], "B", ""
            else:
                self.note = "A is at the bottom or the right"
        elif self.wanted == "B":
            if control in self.ASKED and self.ASKED[control] != self.found:
                self.wanted, self.note = None, "Saved"
                return self.found
            self.start()
            self.note = "That didn't fit. Start again"
        return None

    def draw(self, ctx, layout):
        if self.wanted:
            text(ctx, 0, -34, 18, WHITE, "On the gamepad, press")
            text(ctx, 0, -10, 18, WHITE, "the button marked")
            text(ctx, 0, 28, 44, DOWN, self.wanted)
            text(ctx, 0, 66, 14, AMBER, self.note)
            return
        for control, x, y in (("north", 0, -56), ("west", -24, -32), ("east", 24, -32), ("south", 0, -8)):
            disc(ctx, TRIED, x, y, 14)
            text(ctx, x, y + 1, 18, WHITE, pad.name(control, layout))
        text(ctx, 0, 24, 18, WHITE, "Nintendo letters" if layout == "nintendo" else "Xbox letters")
        text(ctx, 0, 43, 13, GREY, self.WHERE[layout])
        text(ctx, 0, 62, 15, GREEN, self.note)


class ButtonTest:
    title = "Button test"

    def __init__(self):
        self.clear()

    def clear(self):
        self.pad = None
        self.tried = set()
        self.last = None
        self.times = 0  # the last control's presses in a row: a worn button can count twice

    def seen(self, p, new):
        """Pad p has sent a report; new: the controls it pressed."""
        self.pad = p
        for control in new:
            self.times = self.times + 1 if control == self.last else 1
            self.last = control
            self.tried.add(control)

    def colour(self, control):
        if self.pad and control in self.pad.down:
            return DOWN
        return TRIED if control in self.tried else IDLE

    def draw(self, ctx, layout):
        words = pad.name(self.last, layout) if self.last else "Press everything"
        text(ctx, 0, -80, 20, GREEN, words)
        triggers = self.pad.triggers if self.pad else (0, 0)
        for control, x, pull in (("lt", -76, triggers[0]), ("rt", 32, triggers[1])):
            box(ctx, TRIED if control in self.tried else IDLE, x, -62, 44, 9)
            if pull:
                box(ctx, DOWN, x, -62, max(1, pull * 44 // 255), 9)
        box(ctx, self.colour("lb"), -80, -50, 48, 9)
        box(ctx, self.colour("rb"), 32, -50, 48, 9)
        sticks = self.pad.sticks if self.pad else (0, 0, 0, 0)
        for control, x, y, dx, dy in (("lstick", -62, -12) + tuple(sticks[:2]), ("rstick", 34, 38) + tuple(sticks[2:])):
            disc(ctx, self.colour(control), x, y, 22)
            disc(ctx, WHITE, x + dx * 14 // 100, y - dy * 14 // 100, 6)
        for control, x in (("back", -28), ("guide", -8), ("start", 12)):
            box(ctx, self.colour(control), x, -17, 16, 10)
        for control, x, y in (("up", -41, 16), ("down", -41, 46), ("left", -56, 31), ("right", -26, 31)):
            box(ctx, self.colour(control), x, y, 14, 14)
        for control, x, y in (("north", 64, -30), ("west", 46, -12), ("east", 82, -12), ("south", 64, 6)):
            colour = self.colour(control)
            disc(ctx, colour, x, y, 10)
            text(ctx, x, y + 1, 14, BLACK if colour == DOWN else WHITE, pad.name(control, layout))
        text(ctx, 0, 72, 14, WHITE, "%d of %d tried" % (len(self.tried), len(pad.CONTROLS)))
        if self.times > 1:
            text(ctx, 0, 87, 13, GREY, "%d times" % self.times)


class StickTest:
    title = "Stick test"
    HALF = 34    # half a stick's square, in pixels
    CELLS = 10   # across the square: where each stick has been

    def __init__(self):
        self.clear()

    def clear(self):
        self.pad = None
        self.been = (set(), set())

    def seen(self, p, new):
        self.pad = p
        for n in (0, 1):
            x, y = p.sticks[2 * n:2 * n + 2]
            self.been[n].add((self.cell(x), self.cell(-y)))

    def cell(self, v):
        return min(self.CELLS - 1, (v + 100) * self.CELLS // 200)

    def draw(self, ctx, layout):
        sticks = self.pad.sticks if self.pad else (0, 0, 0, 0)
        triggers = self.pad.triggers if self.pad else (0, 0)
        text(ctx, 0, -76, 14, WHITE, "Turn each stick right round")
        size = 2 * self.HALF // self.CELLS
        for n, middle, label in ((0, -44, "Left"), (1, 44, "Right")):
            x, y = sticks[2 * n:2 * n + 2]
            top = -22 - self.HALF
            box(ctx, IDLE, middle - self.HALF - 1, top - 1, 2 * self.HALF + 2, 2 * self.HALF + 2)
            box(ctx, BLACK, middle - self.HALF, top, 2 * self.HALF, 2 * self.HALF)
            for cx, cy in self.been[n]:
                box(ctx, TRIED, middle - self.HALF + cx * size, top + cy * size, size, size)
            disc(ctx, WHITE, middle + x * self.HALF // 100, -22 - y * self.HALF // 100, 4)
            text(ctx, middle, 23, 13, GREY, label)
            centred = max(abs(x), abs(y)) <= DEAD
            text(ctx, middle, 39, 14, GREEN if centred else WHITE, "%d, %d" % (x, y))
        text(ctx, 0, 58, 13, GREY, "Let go: green is centred")
        text(ctx, 0, 76, 14, WHITE, "Triggers %d%%  %d%%" % tuple(t * 100 // 255 for t in triggers))
