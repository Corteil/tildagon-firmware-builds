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

For the 2026 badge. Base **v2.2.1-rc1** (`ee80b27`), plus, in this order:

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
