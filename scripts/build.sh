#!/bin/bash
# Build Tildagon firmware from a recipe in builds/<name>/build.conf.
#
#   scripts/build.sh builds/<name>            merge PRs, patch, build
#   scripts/build.sh builds/<name> --no-merge rebuild the existing tree as is
#
# Source tree:  work/<name>/badge-2024-software  (not committed)
# Output:       out/<name>/                      (not committed)
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
RECIPE=$(cd "$1" && pwd); shift
NAME=$(basename "$RECIPE")
MERGE=1
[ "${1:-}" = "--no-merge" ] && { MERGE=0; shift; }
# shellcheck source=/dev/null
source "$RECIPE/build.conf"

SRC=$ROOT/work/$NAME/badge-2024-software
OUT=$ROOT/out/$NAME
DOCKER=docker
docker info >/dev/null 2>&1 || DOCKER="sudo docker"

if [ "$MERGE" = 1 ]; then
    if [ ! -d "$SRC/.git" ]; then
        mkdir -p "$(dirname "$SRC")"
        git clone "$UPSTREAM" "$SRC"
    fi
    cd "$SRC"
    git config user.name >/dev/null || git config user.name "tildagon-firmware-builds"
    git config user.email >/dev/null || git config user.email "builds@localhost"
    git fetch -q --tags origin
    git checkout -q -f -B "build-$NAME" "$BASE"
    git clean -qfdx -e micropython

    for entry in $PRS; do
        pr=${entry%%:*}; sha=${entry#*:}
        git fetch -q origin "pull/$pr/head"
        git cat-file -e "$sha^{commit}" || { echo "PR #$pr: commit $sha not found"; exit 1; }
        echo "== Merging PR #$pr ($sha)"
        if ! git merge -q --no-ff --no-edit -m "Merge PR #$pr ($sha)" "$sha"; then
            [ -d "$RECIPE/resolutions/$pr" ] || { echo "PR #$pr conflicts and there is no resolutions/$pr"; git diff --name-only --diff-filter=U; exit 1; }
        fi
        if [ -d "$RECIPE/resolutions/$pr" ]; then
            echo "   applying resolutions/$pr"
            (cd "$RECIPE/resolutions/$pr" && find . -type f) | while read -r f; do
                cp "$RECIPE/resolutions/$pr/$f" "$SRC/$f"; git add "$f"
            done
            if git diff --name-only --diff-filter=U | grep -q .; then
                echo "Unresolved after resolutions/$pr:"; git diff --name-only --diff-filter=U; exit 1
            fi
            if [ -f .git/MERGE_HEAD ]; then
                git commit -q --no-edit
            else
                git commit -q --amend --no-edit
            fi
        fi
    done

    # Our own changes to the badge repo: builds/<name>/patches/*.patch, in name order.
    for p in "$RECIPE"/patches/*.patch; do
        [ -e "$p" ] || continue
        echo "== Applying $(basename "$p")"
        git apply --index "$p"
        git commit -q -m "Apply $(basename "$p")"
    done

    git submodule update --init micropython
    (cd micropython/lib && git submodule init >/dev/null && git submodule update micropython-lib)
    ./scripts/firstTime.sh

    # Our own changes to MicroPython, after upstream's: builds/<name>/micropython-patches/*.diff
    for p in "$RECIPE"/micropython-patches/*.diff; do
        [ -e "$p" ] || continue
        echo "== Applying micropython $(basename "$p")"
        (cd micropython && git apply "$p")
    done
fi

cd "$SRC"
# A tree built before keeps its settings and frozen names: changed sdkconfig files
# would be ignored, and new names clash.
B=$SRC/micropython/ports/esp32/build-tildagon
rm -rf "$B/sdkconfig" "$B/frozen_content.c" "$B/frozen_mpy"
echo "== Building in $IDF_IMAGE"
$DOCKER run --rm --env TARGET=esp32s3 -v "$SRC":/firmware \
    -u "$(id -u):$(id -g)" -e HOME=/tmp "$IDF_IMAGE" "$@"

mkdir -p "$OUT"
cp "$B/micropython.bin" "$B/micropython.elf" "$B/bootloader/bootloader.bin" \
   "$B/partition_table/partition-table.bin" "$B/ota_data_initial.bin" "$OUT/"
[ -f "$B/tildagon.txt" ] && cp "$B/tildagon.txt" "$OUT/"
cp "$B/flash_args" "$OUT/" 2>/dev/null || true
{
    echo "recipe: $NAME"
    echo "built:  $(date -u +%Y-%m-%dT%H:%M:%SZ) on $(hostname)"
    echo "base:   $BASE"
    echo "head:   $(git rev-parse HEAD)"
    echo "image:  $IDF_IMAGE"
    echo "prs:    $(echo $PRS)"
    for p in "$RECIPE"/patches/*.patch "$RECIPE"/micropython-patches/*.diff; do
        [ -e "$p" ] && echo "patch:  $(basename "$p")  $(sha256sum "$p" | cut -c1-16)"
    done
    git log --oneline --first-parent "$BASE..HEAD"
} > "$OUT/BUILD_INFO.txt"
ls -l "$OUT"
echo "== Done: $OUT"
