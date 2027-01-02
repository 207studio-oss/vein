# Changelog

All notable changes to VEIN are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## Unreleased

### Changed

- **Upgraded baseline to Blood `0.0.30`.** Updated CI workflows, `package.lock`, documentation, and Blood `0.0.30` safe CLI flags (`--frozen`, `--offline`, `--symbols`, `--export-rt`, `--wasm-stack-size`). Untraced `BLOOD_TOOLCHAIN_REPO` and `BLOOD_PKG_*` environment overrides bypass the cache.
- **Non-Windows AArch64 Clang 18+ / Apple Clang 17+ floor.** Updated host toolchain requirements and probing docs for Blood `0.0.30` (Linux arm64 Clang 18+ such as `clang-19`/`lld-19`, macOS Apple Clang 17+).
- **`Ffi.links` target selector manifest support.** Modeled Blood's `Ffi.links` (`Link { target: ..., ... }`) entries alongside the OS `Link` blocks so non-host target entries are ignored while matching or unscoped native link inputs still bypass.
- **Crate-wide hot-path I/O, memory, and allocation optimizations.** Converged `origin/main` and `oss/main` async snapshot/publish paths, moved blob staging/ingest to single-pass streaming, added a fast-path store open, replaced byte-by-byte buffer growth in `vein-fixture` with pre-sized `Bytes` appends, and cleaned up `vein-cli` lint findings (`unmarked_copy`, `bool_param_flag`, `shadowed_param`, `unused_fails`, `silent_catch`, and `needless_clone` calls).
- **Upgraded baseline to Blood `0.0.28`.** Updated `workspace.blood` (`Grant.source`), crate `package.blood` workspace dependencies and `allow_ffi`, `package.lock`, `tls.Unaudited` provider wiring for `http.ClientFetch`, and CI workflows.
- **Session forking works with Blood 0.0.28's out-of-checkout store rule.** When `VEIN_FORK` is enabled (`1` or `auto`), VEIN manages per-worktree compiler DBs under `$VEIN_HOME/worktrees/<hash>/store-main` via `BLOOD_DB` while staying compatible with legacy `.blood/store-main` stores.
- **Manifest soundness for Blood 0.0.28.** `Ffi.archives` and Windows `windows: Windows { icon: … }` now bypass the cache cleanly (ignoring `windows: Windows` on Linux and macOS).
- A miss lets the compiler write the planned output path directly, keeps a copy of any previous output so a failed compile can restore it, and watches the workspace for unexpected file changes during the compile. On Windows and macOS the watch ignores paths under dot-directories such as `.blood`, matching the Linux watch. Compiler stage directories beside the output are ignored, and the macOS watch waits for FSEvents to deliver before deciding whether the compile stayed undisturbed. The watch is drained while the compiler runs, and a notify-buffer overflow falls back to comparing the workspace listing. Compiler sidecars beside the planned output, including a Windows import library and an Apple `.dSYM`, are ignored. Blood atomic-write siblings named `.<leaf>.blood-tmp-<pid>-<n>` are ignored as well. On macOS and Windows, a watch event for a path whose mark is unchanged since the watch started is ignored, so a late notification for an earlier build output does not count as a change. Directory stamps enumerate the directory before reading its mark, so a parent-directory change is visible on Windows.
- CAS publish (hashing outputs, writing blobs, recording the generation and updating the probe index) runs in a detached `vein __publish` child. `VEIN_SYNC_SNAPSHOT=1` keeps publish and the `.blood` snapshot on the calling process. Lookup, `status`, `du` and `verify` finish any pending publish ticket first.
- `VEIN_NO_DAEMON=1` forces the compiler daemon off.
- `patches/vein-driver.patch` applies to Blood 0.0.22. The driver daemon accepts `--release` builds and keeps the query session across emission while RSS stays inside the daemon budget (2048 MiB by default), so a later 1-line `--release` edit reuses warm compiler state. `scripts/sync-driver.sh` finds `llvm-profdata` when Clang prints a bare tool name, and on Linux x86_64 it builds the driver for `x86-64-v3`, matching the official Blood release.

## v0.2.1 - 2026-12-26

### Added

- `VEIN_WORKERS` distributes LLVM IR compilation to matching `vein serve` workers through `GET /v1/worker-info` and `POST /v1/compile-shard`, with token authentication and local fallback.

### Fixed

- Windows `Link { libs: [...] }` entries that name standard OS/SDK import libraries such as `ntdll` no longer bypass the cache. Those names are hashed with the package manifest and the Windows SDK toolchain digest. Unknown or path-like native libraries still bypass.
- `VEIN_WORKERS` no longer sets `BLOOD_CC` when it was unset. Blood 0.0.22 then keeps its own IR backend, so a Linux release build stays byte-identical to stock `blood`. When `BLOOD_CC` already names Clang, remote `/v1/compile-shard` objects stay byte-identical to a local Clang compile, and the Unix shim directory keeps the compiler's sibling `ld.lld` so Blood links with the same LLD as stock `blood`.
- Remote compilation preserves the original `.ll` basename for byte-identical Linux ELF `STT_FILE` records.
- Blood invokes VEIN directly on Windows and preserves Clang driver selection on Unix. The shard protocol accepts the Windows CRT and address-significance flags emitted by Blood.
- CI retries transient failures when downloading Blood and the hygiene tools.

### Changed

- When a `.blood` session snapshot is due, VEIN starts a detached background snapshot and returns after publishing the output. `VEIN_SYNC_SNAPSHOT=1` keeps the snapshot on the calling process. The snapshot child and later builds share a per-worktree lock, and a snapshot whose sources changed again is skipped.
- `vein watch` polls every 50 ms by default, starts the first pre-warm without waiting for a second poll, and cancels an in-flight pre-warm when a newer edit arrives. A foreground `vein blood` of the same key coalesces onto that pre-warm or hits once it has stored the result.
- **Only targets for the host OS are cacheable.** This withdraws the universal target caching announced in v0.2.0. A `--target` for any other OS (iOS, Android, WASM/WASI or another desktop OS), and a host build with `BLOOD_NATIVE_TARGET` set, now bypass the cache, because VEIN does not hash the tools the compiler finds for them.
- More host tools are part of the toolchain digest: `ar`, `llvm-ar`, `objcopy` and `llvm-objcopy` on Linux, `libtool` and `libLTO.dylib` in the selected Apple toolchain, and the libLLVM libraries the compiler probes for.
- `BLOOD_LLVM_DLL`, a `BLOOD_CC` that does not name an executable file, and an environment entry that is not UTF-8 now bypass the cache. A bypassed compiler receives the environment byte for byte.
- An invalid `VEIN_MEM_LIMIT` or `VEIN_OUTPUT_LOCK_MS` is an error: `vein blood` exits 2 and `vein doctor` reports a failure.
- Without a store root (no `VEIN_HOME` and no absolute home directory), `vein blood` warns and runs uncached instead of creating a store under the working directory. Commands that need a store exit 1.
- `vein watch` passes the caller's `TMPDIR` through, so it talks to the same compiler daemon as your own builds. An interrupted `vein bench` exits 128 plus the signal number.
- `vein blood` and `vein daemon` exit 1 when the compiler's output cannot be written and the compiler exited 0. A closed pipe is not an error.
- **Existing caches start cold.** The schema version is now `vein-2` and generations are stored as `VEIN-GEN-2`, so records written by earlier versions are never looked up, and recorded memory peaks start again. `vein status` still lists the old files in `rss/`; they are never read for admission and can be deleted. `vein verify` reports old generations as corrupt until `vein gc` removes them. Upgrade a `vein serve` host together with its clients.
- Generations no longer store peak memory, duration or creation time, so every stored field is covered by the generation digest.
- A compile's predicted memory is the largest of its last 8 recorded peaks, or 1 GiB without history.
- `vein status` prints live leases as `<family> <size>, <n> cpu`. Lease records are `VEIN-LEASE-2`; while an older VEIN holds a lease in the same store, admission waits for it.

## v0.2.0 - 2026-12-25

Universal multi-platform release on **Blood 0.0.22** with native Windows execution CI, universal target caching, byte-identical SHA-256 gates on every host, and zero miss-path overhead.

### Added

- **First-class Windows x86-64 support & native CI (`windows-latest`).** Full Windows runtime support (`vein-sys`, `vein-runtime`), `lld-link`/`link`/`LLVM-C.dll`/`VCToolsInstallDir`/`WindowsSdkDir` toolchain keying, and a native `windows-latest` CI job building `vein.exe` on official Blood `0.0.22` and verifying execution, cache hit replay, space-containing paths, and `stock == miss == hit` SHA-256 byte-identicality.
- **Universal target caching.** All valid `--target` triples (Linux, macOS, Windows, iOS, WASM/WASI, Android) are now cacheable, with `wasm-ld`/`WASI_SYSROOT` keying and `.wasm` default output detection.
- **Per-host SHA-256 byte-identicality CI gate.** Every CI host (`ubuntu-latest`, `ubuntu-24.04-arm`, `macos-15`, `windows-latest`) verifies `stock == vein miss == vein hit` byte-for-byte.

### Changed

- **Upgraded baseline to Blood `0.0.22`** (official ThinLTO+PGO binaries on Linux x64/arm64, macOS arm64, and Windows x64).
- **Eliminated miss-path overhead.** Synchronous `.blood` session snapshots now default to off (`VEIN_FORK` defaults to `Never`; `VEIN_FORK=1` or `VEIN_FORK=auto` remains available), `BLOOD_OBJ_CACHE` is no longer diverted away from Blood's shared `~/.cache/blood/objs` by default, and toolchain hashing overlaps compilation whenever the toolchain summary is uncached (including after compiler/SDK upgrades).
- **VEIN auto-sizes `BLOOD_JOBS` from admission CPU slots and active leases.** Solo cold builds use all available cores while concurrent compiles share capacity without oversubscribing (`BLOOD_JOBS` is excluded from the cache key). On Blood `0.0.22`, VEIN beats stock even on zero-cache cold builds (`1.33×` faster, `0.21%` wrapper overhead) and real 1-line code edits (`1.06×` faster) while staying 100% byte-identical.

### Fixed

- **Removed non-byte-identical precompiled `std` archive widening** from `patches/vein-driver.patch` that broke Linux sealing and increased binary size.
- **Isolated `DEVELOPER_DIR` and `PATH` in toolchain tests** (`evidence_tests.blood`, `exec_tests.blood`), eliminating macOS CI timeouts (`23,633 ms -> 115 ms`).
- **On macOS, replacing `clang`, `ld`, or `wasm-ld` on `PATH` invalidates the toolchain key.**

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
