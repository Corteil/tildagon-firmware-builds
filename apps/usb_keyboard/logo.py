"""The main page's picture: a keyboard and a mouse, each in its own colour."""

import math

KEYS = [(-60 + n * 9, -62, 6) for n in range(8)] + [(-56 + n * 9, -53, 6) for n in range(7)]
KEYS += [(-60, -44, 9), (-48, -44, 45), (0, -44, 9)] + [(-60 + n * 9, -35, 6) for n in range(8)]


def rounded(ctx, x, y, wide, high, r):
    """An outline, by hand as ctx has no such shape (as in the HDMI manager)."""
    ctx.begin_path()
    ctx.move_to(x + r, y)
    ctx.line_to(x + wide - r, y)
    ctx.arc(x + wide - r, y + r, r, -math.pi / 2, 0, False)
    ctx.line_to(x + wide, y + high - r)
    ctx.arc(x + wide - r, y + high - r, r, 0, math.pi / 2, False)
    ctx.line_to(x + r, y + high)
    ctx.arc(x + r, y + high - r, r, math.pi / 2, math.pi, False)
    ctx.line_to(x, y + r)
    ctx.arc(x + r, y + r, r, math.pi, math.pi * 1.5, False)
    ctx.close_path()
    ctx.stroke()


def line(ctx, x, y, to_x, to_y):
    ctx.begin_path()
    ctx.move_to(x, y)
    ctx.line_to(to_x, to_y)
    ctx.stroke()


def draw(ctx, keyboard, mouse, crossed=None):
    """keyboard, mouse: their colours. crossed: a colour to cross them out in."""
    ctx.save()
    ctx.line_width = 3
    ctx.rgb(*keyboard)
    rounded(ctx, -68, -69, 85, 47, 7)
    for x, y, wide in KEYS:
        ctx.rectangle(x, y, wide, 6).fill()
    ctx.rgb(*mouse)
    rounded(ctx, 33, -69, 34, 47, 16)
    line(ctx, 34, -48, 66, -48)
    line(ctx, 50, -62, 50, -55)
    line(ctx, 50, -70, 50, -78)
    if crossed:
        ctx.line_width = 5
        ctx.rgb(*crossed)
        line(ctx, -72, -18, 72, -74)
    ctx.restore()
