#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VEIN_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PATCH_FILE="${VEIN_DRIVER_PATCH:-$VEIN_ROOT/patches/vein-driver.patch}"
BLOOD_BIN="${VEIN_STOCK_BLOOD:-$(command -v blood || echo "$HOME/.blood/bin/blood")}"
INSTALL_DIR="${VEIN_INSTALL_DIR:-$VEIN_ROOT}"
BLOOD_REPO="${VEIN_BLOOD_REPO:-https://github.com/anomalyco/blood}"

if [ ! -x "$BLOOD_BIN" ]; then
  echo "vein driver sync: stock blood binary not found at $BLOOD_BIN" >&2
  exit 1
fi

if [ ! -f "$PATCH_FILE" ]; then
  echo "vein driver sync: patch file not found at $PATCH_FILE" >&2
  exit 1
fi

VER_LINE="$("$BLOOD_BIN" --version)"
TAG="${VEIN_BLOOD_TAG:-v$(printf '%s\n' "$VER_LINE" | awk '{print $2}')}"
echo "vein driver sync: target blood $TAG ($VER_LINE)"

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/vein-driver-sync.XXXXXX")"
cleanup() { rm -rf "$WORK_DIR"; }
trap cleanup EXIT

git clone --depth 1 --branch "$TAG" "$BLOOD_REPO" "$WORK_DIR/blood"
git -C "$WORK_DIR/blood" apply --3way "$PATCH_FILE"

mkdir -p "$INSTALL_DIR"
TMP_BIN="$INSTALL_DIR/.vein-blood-driver.tmp.$$"
TMP_STD="$INSTALL_DIR/.std-store.tmp.$$"
rm -rf "$TMP_BIN" "$TMP_STD"

(
  cd "$WORK_DIR/blood"
  "$BLOOD_BIN" build --release blood.drive.main -o "$TMP_BIN"
  "$TMP_BIN" build --std-store "$TMP_STD"
)

rm -rf "$INSTALL_DIR/std-store"
mv "$TMP_STD" "$INSTALL_DIR/std-store"
mv "$TMP_BIN" "$INSTALL_DIR/vein-blood-driver"
chmod +x "$INSTALL_DIR/vein-blood-driver"

echo "vein driver sync: installed $INSTALL_DIR/vein-blood-driver and $INSTALL_DIR/std-store for $TAG"
