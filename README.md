# tildagon-firmware-builds

Recipes and scripts for building custom Tildagon badge firmware
([emfcamp/badge-2024-software](https://github.com/emfcamp/badge-2024-software))
from a release tag plus open pull requests. Each recipe can be built again
later and gives the same tree.

```
builds/<name>/build.conf     base tag, PRs (pinned commits), build image
builds/<name>/resolutions/   files to use where PRs conflict, per PR
scripts/build.sh             merge, patch, build in Docker -> out/<name>/
scripts/flash.sh             flash out/<name>/ to a badge
work/  out/                  source trees and build output (not committed)
```

## Build environment

Builds run in the upstream CI image `ghcr.io/emfcamp/esp_idf:v5.5.1`
(ESP-IDF 5.5.1 plus Pillow, multi-arch, so it runs natively on a Raspberry
Pi 5 / arm64). Setup on the Pi (one-off):

```sh
sudo apt install docker.io
sudo usermod -aG docker $USER      # log out and in; scripts fall back to sudo
docker pull ghcr.io/emfcamp/esp_idf:v5.5.1
```

## Usage

```sh
scripts/build.sh builds/2026-v2.2.1-rc1-mirror               # full build
scripts/build.sh builds/2026-v2.2.1-rc1-mirror --no-merge    # rebuild tree as is
scripts/flash.sh out/2026-v2.2.1-rc1-mirror                   # badge plugged in, running or in bootloader
```

`build.sh` resets `work/<name>/badge-2024-software` to the base tag, merges
each PR at its pinned commit in the listed order, copies in
`resolutions/<pr>/` after that PR's merge, runs upstream's
`scripts/firstTime.sh` (MicroPython patches) and builds. The output and a
`BUILD_INFO.txt` (head commit, PRs, image) go to `out/<name>/`.

**Flashing:** `flash.sh` finds the badge by USB ID. If it's running
MicroPython it reboots it into the ROM bootloader with `machine.bootloader()`
over the REPL, so no buttons are needed; after flashing it resets the badge
into the new firmware. Give a port as the second argument to skip detection.
If the badge doesn't answer on its REPL, enter the bootloader by hand: power
off from the menu, hold BOOP while plugging USB in and keep holding a few
seconds (it enumerates as `303a:1001`). `flash.sh` writes the bootloader,
partition table, OTA data and app only; the filesystem with your apps and
settings is left alone. The EMF [web flasher](https://emfcamp.github.io/badge-2024-software/)
installs stock firmware and removes these changes.

**New recipe:** copy a `builds/` directory, edit `build.conf`, delete
`resolutions/`, run `build.sh`. If a merge conflicts it stops and lists the
files; resolve them in `work/<name>/badge-2024-software`, copy the resolved
files into `builds/<name>/resolutions/<pr>/` (same relative paths) and run
it again.

## Builds

### 2026-v2.2.1-rc1-mirror

Made for the 2026 badge. The base board is the same on the 2024 badge and the firmware checks which
top board is fitted, so it runs there too: the usbhost build below was tried on both on 2026-12-25. Base **v2.2.1-rc1** (`ee80b27`), plus, in this order:

| PR | What | Commit |
|---|---|---|
| [#450](https://github.com/emfcamp/badge-2024-software/pull/450) | Interrupt-driven 2026 front board (cap touch, proximity) | `32d08a5` |
| [#452](https://github.com/emfcamp/badge-2024-software/pull/452) | Selective I2C scan | `24cc5ca` |
| [#455](https://github.com/emfcamp/badge-2024-software/pull/455) | Tildagon I2C manager | `6c5fea5` |
| [#458](https://github.com/emfcamp/badge-2024-software/pull/458) | Fix accessibility handler event import | `d24c3e4` |
| [#459](https://github.com/emfcamp/badge-2024-software/pull/459) | MicroPython heap churn reduction | `6631956` |
| [#454](https://github.com/emfcamp/badge-2024-software/pull/454) | Display sinks, screen mirroring, 2nd display (`display.get_framebuffer()`, needed by Screengrab and the HDMI hexpansion) | `53d4448` |

Notes:

- **#450 + #455 conflict.** #455 changes the AW9523B IRQ callback from
  `(void* args, uint8_t event)` with a 4-argument `aw9523b_irq_register()`
  to `(dev, pin, event)` with 3 arguments. #450 adds two callbacks in the
  old style (`iox_cb`, `cy8cmbrx_cb`). `resolutions/455/` moves both to the
  new API: the `iox_cb` conflict takes #455's version, and the
  `PR455_compatibility.txt` fix is applied to `tildagon_frontboard.c`,
  `tildagon_frontboard.h` (now includes `aw9523b.h`) and
  `tildagon_power.c`.
- **#458 + #459 conflict** on the imports in
  `modules/system/scheduler/__init__.py`. `resolutions/459/` keeps both:
  #458's corrected `ReplaceAccessibilityHandlerEvent` and #459's
  `DEBUG_PERF` import. (#458 keeps the misspelled name as an alias in
  `system/a11y/events.py`.)
- #452 adds `patches/micropython-i2c-scan.diff` to `firstTime.sh`, so the
  MicroPython submodule gets four patches instead of three.
- #454 merged cleanly on top of the rest.

Built 2026-11-13 on a Raspberry Pi 5 (arm64) in `ghcr.io/emfcamp/esp_idf:v5.5.1`:
merged head `8f3f3ae`, `micropython.bin` 2,296,096 bytes (10% of the
2.4 MB app partition free). No compiler warnings in the files the merges or
resolutions touch. Replaying the recipe gives the same tree as the hand
merge it was taken from (`73eb04a`). The binaries are attached to the
GitHub release `2026-v2.2.1-rc1-mirror`.

### 2026-v2.2.1-rc1-usbhost

The build above plus:

- **`usbhost`** (`patches/0001`, `0003`): the second USB-C port (J8) as a USB host. It
  takes one USB serial device (such as the 2022 TiDAL badge in tildagon-brain-slug), and up to
  four keyboards and mice, directly or behind a hub. The functions are listed at the top of
  `drivers/tildagon_usb/tildagon_usbhost.c`.
- **`events.mouse.MouseEvent`** (`0003`): a mouse's movement, wheel and buttons.
- The `ctx.texture` fix (`0002`).
- **Pictures with too little memory** (`0006`, newer than the release below): the picture is left out,
  where the badge used to restart. It is drawn once there is enough memory again.
  Tested on a 2026 badge on 2026-12-28 by drawing 30 photos without freeing any. The keyboard, mouse and gamepad
  have not been tried again with it.

**Status:** built from a fresh clone and run on a badge on 2026-12-25: a keyboard with a hub in it, a
mouse in that hub, and an Xbox 360 type gamepad on its own all work. A keyboard, mouse and gamepad
together do not (see Limits). Serial works too: a TiDAL badge answered 200 commands out of 200. That was a
2026 badge. On a 2024 badge the buttons, lights, Wi-Fi, a keyboard, a gamepad and the HDMI hexpansion work.

Release: `v2.2.1-rc1-usbhost`, a test release.

`apps/usb_keyboard/` is the app that goes with it. It sends the keys as the Keyboard
Hexpansion does. Copy the folder to `/apps/usb_keyboard/`, open **USB keyboard** and press C.
On the main page the keyboard and the mouse are each green when plugged in, amber while it waits for
one, and grey when USB is off. The badge's left and right buttons change the page:

- **Options**: C to change them, then up and down to pick, left and right to change, and C when done.
  They are saved: the layout (UK or US), Num Lock when a keyboard is plugged in, the mouse's speed,
  which hand it is for, and which way the wheel goes. With Num Lock on, the Raspberry Pi keyboard's
  letters on the right type numbers.
- **Keyboard test**: a drawing of the keys. Yellow is down, green has been pressed. It names the last
  key as it would be typed, with its USB number, and counts the most keys down at once.
  C clears it. Keys that aren't in the drawing still show their number.
- **Mouse test**: the buttons, a pointer, marks where it was clicked, the total movement and wheel
  turns, and the time between two left clicks. It shows what apps get, so after the options.

Tests: `python3 apps/usb_keyboard/tests/test_usb_keyboard.py`.

`apps/usb_gamepad/` tests and sets up a wired gamepad (Xbox 360 type). Copy the folder to
`/apps/usb_gamepad/`, open **USB gamepad** and press C. Left and right change the page:

- **Setup**: asks for the button marked A, then B, as a gamepad can't say whether its letters are laid out
  as Xbox's or Nintendo's. It is saved in the badge's settings as `gamepad_labels` (`"xbox"` or
  `"nintendo"`), for any app to read. Ace: HDMI does.
- **Button test**: a drawing of the gamepad. Yellow is down, green has been pressed.
- **Stick test**: where each stick has been, and how far off centre it rests.

USB is on only while this app is open, so it doesn't take the gamepad's reports from a game. If USB keyboard is on,
switch it off there first.

Tried on a 2024 badge on 2026-12-25 with a gamepad that has Nintendo letters: setup and both tests work.

Tests: `python3 apps/usb_gamepad/tests/test_usb_gamepad.py`.

While USB host is on, a computer can still reach the badge through a hexpansion port with the
[Serial link](https://github.com/Corteil/tildagon-serial-link) app.

Limits:

- While it is on, the computer on the other port is cut off (one USB controller for both):
  no REPL, no `mpremote`. It is off after a restart.
- USB host and the radio did not work together in one early test (2026-12-05): J8 stopped answering
  until a reset. A game over ESP-NOW with a gamepad in J8 worked on 2026-12-25. USB host with Wi-Fi
  has not been retested.
- The ESP32-S3 has 8 USB channels. A hub takes 2, and a keyboard or mouse 2. So media keys,
  which take one more, are left out. A gamepad doesn't work at the same time as a keyboard and mouse in
  a hub (tried 2026-12-25), most likely because there are no channels left for it.
- A USB-A plug needs an adapter to USB-C made for hosts ("OTG"), or the badge doesn't see that
  something is there and gives no 5 V.

First test, in this order, with a computer on the other port to copy files first:

1. `tildagon/usb_startstop.py` from brain slug with J8 empty: the REPL comes back each time.
2. The mouse alone in J8: the page says `1 mouse`; move, click, wheel on the mouse test page.
3. The Raspberry Pi keyboard alone: `1 keyboard`. This is the first test of a hub. Every key on
   the keyboard test page.
4. The mouse in the keyboard's own socket: `1 keyboard, 1 mouse`.
5. Switch off with everything plugged in: the REPL comes back. Then on again, and unplug and
   replug each.
6. The TiDAL with brain slug's `usb_demo.py`, to check serial still works.

## Licence

MIT, see [LICENSE](LICENSE). The files in `builds/*/resolutions/` and the patches are changes to
[the badge firmware](https://github.com/emfcamp/badge-2024-software) (MIT, copyright Electromagnetic Field) and to
MicroPython (MIT), and stay under those licences.
