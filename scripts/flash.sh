#!/bin/bash
# Flash a built firmware from out/<name>/ to a badge in bootloader mode.
#
#   scripts/flash.sh out/<name> [port]     (port defaults to /dev/ttyACM0)
#
# Bootloader mode: unplug USB, power off, hold BOOP while plugging USB in and
# keep holding a few seconds. The badge shows up as 303a:1001 (Espressif).
# Afterwards unplug and replug USB to boot the new firmware.
#
# Writes bootloader, partition table, OTA data and app only, using the
# offsets from the build's flash_args. The filesystem partition (your apps
# and settings) is not touched.
set -euo pipefail

OUT=$(cd "$1" && pwd)
PORT=${2:-/dev/ttyACM0}
IMAGE=$(sed -n 's/^image: *//p' "$OUT/BUILD_INFO.txt")
DOCKER=docker
docker info >/dev/null 2>&1 || DOCKER="sudo docker"

[ -f "$OUT/flash_args" ] || { echo "no flash_args in $OUT"; exit 1; }
lsusb | grep -q '303a:1001' || echo "warning: no ESP32-S3 bootloader (303a:1001) on USB; is the badge in bootloader mode?"

# flash_args names files relative to the build dir; out/ holds them flat.
sed -E 's#[^ ]*/([^/ ]+\.bin)#\1#g' "$OUT/flash_args" > "$OUT/flash_args.flat"
echo "== Flashing $OUT to $PORT"
cat "$OUT/flash_args.flat"

$DOCKER run --rm --device "$PORT:/dev/ttyUSB0" -v "$OUT":/out -w /out \
    --entrypoint /opt/esp/entrypoint.sh "$IMAGE" \
    python -m esptool --chip esp32s3 -p /dev/ttyUSB0 -b 460800 \
    --before default_reset --after no_reset write_flash @flash_args.flat
echo "== Done. Unplug and replug USB to boot."
