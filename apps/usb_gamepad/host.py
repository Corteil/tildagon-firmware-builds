"""The USB host, as a gamepad needs it. (The same steps as Ace: HDMI's pad_usb.py.)"""

import time

OFF_MS = 400  # how long the port's 5 V stays off


def start(usbhost):
    """Turn the USB host on, and the port's 5 V off and on around it if it is on already. Some
    pads look for a host only in the first second after they get power, and stop answering once
    a host has gone, so the host comes first and the power after it."""
    try:
        import power
        from machine import I2C
        on = I2C(7).readfrom_mem(0x5A, 2, 1)[0] & 0x10  # the switch's pin, on the port expander
    except (ImportError, OSError):
        on = 0
    if on:
        power.Enable5V(False)
        time.sleep_ms(OFF_MS)
    try:
        usbhost.start()
        if on:
            time.sleep_ms(200)
    finally:
        if on:
            power.Enable5V(True)


def steady_leds(on, was=None):
    """A pad's 250 reports a second make the badge's LEDs flicker: send their data in one go
    instead. Returns how it was sent before, to give back as was."""
    try:
        from esp32 import RMT
        before = RMT.bitstream_rmt()
        RMT.bitstream_rmt(False if on else was)
        return before
    except (ImportError, AttributeError):
        return None
