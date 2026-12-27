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

if [ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] && [ -z "${BLOOD_CPU:-}" ]; then
  export BLOOD_CPU=x86-64-v3
fi

PGO_DEFAULT=0
if [ "$(uname -s)" = Darwin ]; then PGO_DEFAULT=1; fi
PGO="${VEIN_DRIVER_PGO:-$PGO_DEFAULT}"
PROFDATA_TOOL=""
if [ "$PGO" != 0 ]; then
  if [ "$(uname -s)" = Darwin ]; then
    PROFDATA_TOOL="$(xcrun --find llvm-profdata 2>/dev/null || true)"
  else
    printed="$("${BLOOD_CC:-clang}" -print-prog-name=llvm-profdata 2>/dev/null || true)"
    if [ -n "$printed" ] && [ -x "$printed" ]; then
      PROFDATA_TOOL="$printed"
    elif [ -n "$printed" ]; then
      PROFDATA_TOOL="$(command -v "$printed" 2>/dev/null || true)"
    fi
    if [ -z "$PROFDATA_TOOL" ]; then
      PROFDATA_TOOL="$(command -v llvm-profdata 2>/dev/null || true)"
    fi
    if [ -z "$PROFDATA_TOOL" ]; then
      for candidate in llvm-profdata-19 llvm-profdata-18 llvm-profdata-17 llvm-profdata-16; do
        PROFDATA_TOOL="$(command -v "$candidate" 2>/dev/null || true)"
        if [ -n "$PROFDATA_TOOL" ]; then
          break
        fi
      done
    fi
  fi
  if [ -z "$PROFDATA_TOOL" ]; then
    echo "vein driver sync: llvm-profdata not found; building without PGO, the driver will compile slower than stock blood" >&2
  fi
fi

(
  cd "$WORK_DIR/blood"
  if [ -z "$PROFDATA_TOOL" ]; then
    "$BLOOD_BIN" build --release blood.drive.main -o "$TMP_BIN"
  else
    unset BLOOD_LTO BLOOD_NO_LTO BLOOD_PGO_GENERATE BLOOD_PGO_USE LLVM_PROFILE_FILE
    export BLOOD_STD_STORE=0 BLOOD_DAEMON=0
    BOOT="$WORK_DIR/bootstrap-ws"
    mkdir -p "$WORK_DIR/profraw"
    sh tools/stage-bootstrap-ws.sh "$BOOT"
    cd "$BOOT"
    BLOOD_LTO=thin BLOOD_PGO_GENERATE="$WORK_DIR/profraw" "$BLOOD_BIN" --db "$WORK_DIR/build-db" build --release blood.drive.main -o "$WORK_DIR/pgo-gen"
    BLOOD_CALLS=off LLVM_PROFILE_FILE="$WORK_DIR/profraw/blood-%p-%m.profraw" "$WORK_DIR/pgo-gen" --db "$WORK_DIR/train-db" check .
    "$PROFDATA_TOOL" merge -o "$WORK_DIR/blood.profdata" "$WORK_DIR/profraw"/*.profraw
    BLOOD_LTO=thin BLOOD_PGO_USE="$WORK_DIR/blood.profdata" "$BLOOD_BIN" --db "$WORK_DIR/build-db" build --release blood.drive.main -o "$TMP_BIN"
  fi
)
(
  cd "$WORK_DIR/blood"
  "$TMP_BIN" build --std-store "$TMP_STD"
)

rm -rf "$INSTALL_DIR/std-store"
mv "$TMP_STD" "$INSTALL_DIR/std-store"
mv "$TMP_BIN" "$INSTALL_DIR/vein-blood-driver"
chmod +x "$INSTALL_DIR/vein-blood-driver"

echo "vein driver sync: installed $INSTALL_DIR/vein-blood-driver and $INSTALL_DIR/std-store for $TAG"
