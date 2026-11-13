#!/bin/bash
# Flash a built firmware from out/<name>/ to a badge.
#
#   scripts/flash.sh out/<name> [port]
#
# With no port the badge is found by USB ID. If it is running MicroPython
# (16d0:120e) it is put into the ROM bootloader with machine.bootloader()
# over the REPL (this interrupts whatever is running), so no buttons are
# needed. If that fails, enter it by hand: power off from the menu, hold
# BOOP while plugging USB in and keep holding a few seconds (303a:1001).
# After flashing the badge is reset and boots the new firmware.
#
# Writes bootloader, partition table, OTA data and app only, using the
# offsets from the build's flash_args. The filesystem partition (your apps
# and settings) is not touched.
set -euo pipefail

OUT=$(cd "$1" && pwd)
PORT=${2:-}
IMAGE=$(sed -n 's/^image: *//p' "$OUT/BUILD_INFO.txt")
DOCKER=docker
docker info >/dev/null 2>&1 || DOCKER="sudo docker"
[ -f "$OUT/flash_args" ] || { echo "no flash_args in $OUT"; exit 1; }

# Print the serial port of the first USB device with this VID:PID.
find_port() {
    python3 - "$1" <<'EOF'
import sys
from serial.tools import list_ports
vid, pid = (int(x, 16) for x in sys.argv[1].split(":"))
for p in list_ports.comports():
    if p.vid == vid and p.pid == pid:
        print(p.device)
        break
EOF
}

if [ -z "$PORT" ]; then
    PORT=$(find_port 303a:1001)
    if [ -z "$PORT" ]; then
        APP_PORT=$(find_port 16d0:120e)
        [ -n "$APP_PORT" ] || { echo "no badge found (16d0:120e or 303a:1001)"; exit 1; }
        echo "== Badge running on $APP_PORT, rebooting it into the bootloader"
        python3 - "$APP_PORT" <<'EOF'
import sys, time, serial
s = serial.Serial(sys.argv[1], 115200, timeout=1)
s.write(b"\r\x03\x03")          # stop the running app
time.sleep(1)
s.read(8192)
s.write(b"import machine; machine.bootloader()\r\n")
time.sleep(0.5)
try:
    s.close()
except Exception:
    pass                        # the port vanishes as the badge reboots
EOF
        for _ in $(seq 1 40); do
            PORT=$(find_port 303a:1001)
            [ -n "$PORT" ] && break
            sleep 0.5
        done
        [ -n "$PORT" ] || { echo "badge did not enter the bootloader; enter it by hand (see top of this script)"; exit 1; }
    fi
fi

# flash_args names files relative to the build dir; out/ holds them flat.
sed -E 's#[^ ]*/([^/ ]+\.bin)#\1#g' "$OUT/flash_args" > "$OUT/flash_args.flat"
echo "== Flashing $OUT to $PORT"
cat "$OUT/flash_args.flat"

$DOCKER run --rm --device "$PORT:/dev/ttyUSB0" -v "$OUT":/out -w /out \
    --entrypoint /opt/esp/entrypoint.sh "$IMAGE" \
    python -m esptool --chip esp32s3 -p /dev/ttyUSB0 -b 460800 \
    --before default_reset --after hard_reset write_flash @flash_args.flat

for _ in $(seq 1 40); do
    APP_PORT=$(find_port 16d0:120e)
    [ -n "$APP_PORT" ] && break
    sleep 0.5
done
if [ -n "$APP_PORT" ]; then
    echo "== Done. Badge booted on $APP_PORT"
else
    echo "== Flashed, but the badge has not come back up; unplug and replug USB"
fi
