# Changelog

All notable changes to VEIN are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## Unreleased

### Added

- **Windows runtime support (`vein-sys`, `vein-runtime`).** Implemented Windows path handling (`\` separators, drive-letter absolute paths, `parent_dir`, `;`-delimited `PATH`), `.exe` discovery without POSIX execute bits, `LOCALAPPDATA`/`USERPROFILE`/`TEMP` defaults, `IoChild.wait`/`abort` child process waiting in place of `wait4_rusage`, Windows lock/private-directory paths, `.exe`/`.dll`/`.lib` default output naming, and `LIB` in `FIXED_ENV`. Cross-compiled `vein.exe` and verified live cache `miss` → `hit` replay and `vein doctor` on Windows x64 (`207_Studio`).

### Changed

- **VEIN wires `$VEIN_HOME/objs` into `BLOOD_OBJ_CACHE` automatically** (when `BLOOD_OBJ_CACHE` is unset and neither `VEIN_OBJ_CACHE=0` nor `VEIN_EPHEMERAL` is set) and excludes `BLOOD_OBJ_CACHE` from the cache key, letting cold worktrees and new commits reuse unchanged `.o` shards across builds with byte-identical outputs.
- **VEIN auto-sizes `BLOOD_JOBS` from admission CPU slots and active leases.** When `BLOOD_JOBS` is unset (and `VEIN_AUTO_JOBS` is not `0`/`off`/`false`), VEIN sets `BLOOD_JOBS` to `max(1, slots / active_leases)` so solo true first builds use all cores while concurrent compiles share capacity without oversubscribing. `BLOOD_JOBS` is excluded from the cache key because it only changes parallelism, not output bytes.
- **Incremental edits in a worktree with a saved session skip redundant `.blood` snapshots.** Automatic `VEIN_FORK` still snapshots cold/first builds of 1.5 s or more, and refreshes existing sessions only on compiles of 10 s or more (`VEIN_FORK=1` still snapshots every compile).
- **CI runs on macOS and Linux arm64 in addition to Linux x86-64**, plus a Windows IR cross-compile gate (`x86_64-pc-windows-msvc`).

### Fixed

- **On macOS, `vein-blood-driver` compiles about as fast as stock `blood`.** `scripts/sync-driver.sh` built the driver without the ThinLTO and PGO that Blood's macOS release uses, so on an Apple M4 it retired about 35% more instructions on a one-line-edit rebuild. The script now does an instrumented, a training and an optimised pass on macOS (`VEIN_DRIVER_PGO=0` opts out). Linux keeps the plain build unless `VEIN_DRIVER_PGO=1` is set.
- **On macOS, replacing the `clang` or `ld` on `PATH` no longer replays an old result.** Blood runs `clang` from `PATH`, but with Xcode or the Command Line Tools present VEIN only hashed the tools inside them, so a changed Homebrew, Nix or ccache `clang` could still hit. Both `PATH` tools are now part of the toolchain identity. Existing macOS entries miss once after upgrading if these tools were not already covered.

## v0.1.0 - 2026-12-24

First public release. `vein --version` reports `0.1.0`.

VEIN v0.1.0 is a **worktree, multi-agent and Warp Remote CAS cache-hit accelerator** for Blood 0.0.19, not a zero-cache cold-compile accelerator. On a real-world 22k-LOC workspace, cache hits replaced a 19.898 s fresh-worktree release build with a 0.022 s replay (904.5×), an 8.686 s `blood check` with 0.007 s (1,240.9×), and a 233.557 s four-agent build of one commit with 50.791 s of wall time (4.6×, one compile shared by four). A remote cache hit on an empty local store (loopback) took 0.258 s. A true zero-cache cold build still compiles everything: 47.437 s stock against 52.101 s with VEIN, a +9.8% first-miss cost. See [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

### Fixed

- **A `Link` block for another target OS no longer bypasses the cache.** A manifest such as `ffi: Ffi { windows: Link { libs: ["ntdll"] } }` made every build bypass on Linux and macOS, because any native link field counted as an untraced input. Blood only reads `common` and the target OS's `Link` block, so VEIN now ignores the other OSes' blocks. The target OS is the `--target` spelling's OS, else the host's. Link fields in `common` or in the target's block still bypass, and so does everything when `BLOOD_NATIVE_TARGET` is set, the target names no known OS, or the manifest contains text VEIN's scanner does not follow.
- **Pinned workspaces accept `vein-blood-driver`.** VEIN read a compiler's version from its parent directory name (`toolchains/v0.0.19/blood`), so a workspace pinning `toolchain: "0.0.19"` rejected `vein-blood-driver` installed by `scripts/sync-driver.sh`, or any compiler outside such a directory, unless `BLOOD_TOOLCHAIN=local` was exported. VEIN now asks the compiler (`<compiler> --version`, run from `/` with `BLOOD_TOOLCHAIN=local` so Blood answers for the binary itself) only when a pin needs checking, and records the answer in the store keyed by the compiler's path and file identity.
- An empty `BLOOD_TOOLCHAIN` no longer disables the manifest pin check; Blood treats an empty value as unset.

### Changed

- `vein doctor` asks the compiler for its version the same way, so inside a pinned workspace it reports the located binary rather than a toolchain Blood would dispatch to.
- The `manifest pins another toolchain` bypass note names the pin and the version the compiler reports.

### Added

- `vein-core`: BLAKE3 digests with canonical hashing, workspace-relative paths, unit, probe, generation, session and view models, canonical binary codecs, replay validation through an abstract `InputOracle`, fork-base selection and the memory admission model.
- `vein-sys`: atomic file writes, `flock`-based locks, host memory and pressure snapshots, a process runner with peak RSS, and owner-only private directories.
- `vein-runtime`: the content-addressed store with garbage collection and offline verification, digest caches, per-probe singleflight, admission leases with RSS history, `.blood` session snapshots and forking, `file://` and `http(s)://` remote caches, the cache server, and the driver pipeline with bypass rules for anything it cannot trace.
- `vein-cli`: `blood`, `doctor`, `status`, `du`, `verify`, `gc`, `serve`, `toolchain prime [--deps]`, `daemon`, `watch` and `bench`.
- Cold-store builds hash the toolchain while the compiler runs; `vein toolchain prime` hashes it ahead of time and `vein watch` pre-warms the store after edits.
- Automatic discovery of `vein-blood-driver`, daemon modes (`off`, `worktree`, `shared`), a separate upload token for `vein serve`, and library bundles sealed by `vein toolchain prime --deps`.
- `patches/vein-driver.patch` aligned to Blood 0.0.19 and `scripts/sync-driver.sh` to build and install `vein-blood-driver`.
- Regression tests for both bypass bugs: manifest scanning for each target OS, comments and strings, unparseable text, target-to-OS mapping, version-banner parsing, the version record, and end-to-end runs with the real compiler and a fake `vein-blood-driver`.
- Documentation: a new README, `docs/ARCHITECTURE.md`, `docs/CLI.md`, `docs/BENCHMARKS.md` with the raw benchmark CSV, and SVG charts generated from it by `docs/media/render.py`.
- `LICENSE` (MIT), `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1), `SECURITY.md` and this changelog.
- GitHub Actions CI: repository hygiene, secret and private-path leak checks, Markdown link checks, SVG and chart freshness checks, shell script linting, and a Blood 0.0.19 type check, test run and release build.

### Hardened during development

- Test runs are stored only when Blood reports that every verdict was reused, after a test that read state outside the workspace replayed a stale pass.
- Hardening from an internal audit of the cache path: the working directory is never searched for a compiler, every standard-library store the compiler could mount is hashed, output locks live outside the store, outputs are staged privately under their own file names, directories in and above the workspace are stamped around the compile, failed admission is an error rather than a silent bypass, and a cache hit never crosses library bundle states.
- Session snapshots are automatic only after compiles of 1.5 s or more, and garbage collection keeps unreferenced blobs younger than ten minutes so an in-progress upload is not swept.
