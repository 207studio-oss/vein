# Architecture

VEIN is a content-addressed cache in front of the Blood compiler. It accelerates git worktrees, concurrent agents and the Warp Remote CAS by replaying verified results in milliseconds, and can distribute LLVM IR shard compilation across trusted `vein serve` workers on cache misses. This page describes what it hashes, how one invocation runs, how a stored result is checked before it is replayed, and how processes and machines share results and compile work. Everything here is derived from the source in `crates/`; file names are given so you can check.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="media/architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="media/architecture-light.svg">
  <img alt="VEIN architecture: classify, key, look up, replay or compile once" src="media/architecture-light.svg" width="100%">
</picture>

## Crates

| Crate | Role | Depends on |
| :--- | :--- | :--- |
| `vein-core` | Pure domain model: BLAKE3 digests and canonical hashing (`digest.blood`), cache identities `UnitSpec`/`ProbeSpec` and generations (`model.blood`), the binary codec (`codec.blood`), workspace-relative paths (`path.blood`), replay validation and fork selection (`validate.blood`), memory admission (`sched.blood`) and byte sizes (`size.blood`). It uses no system services; validation asks an abstract `InputOracle` that `vein-runtime` provides. | nothing |
| `vein-sys` | OS layer: atomic writes and owner-only (0700) directories (`fs_ops.blood`), exclusive file locks with timed back-off (`lock.blood`), child processes with exit status and peak RSS (`process.blood`), host memory and pressure (`memory.blood`) and host triples (`platform.blood`). | `vein-core` |
| `vein-runtime` | The cache: store (`store.blood`), workspace snapshots (`snapshot.blood`), toolchain identity (`toolchain.blood`), manifest parsing and checks (`manifest.blood`, `checkout.blood`), invocation classification (`invocation.blood`), the run pipeline (`driver.blood`), direct output writes, backups and locks (`staging.blood`, `outputs.blood`), compile disturbance watches (`compile_watch.blood`), async CAS publish (`publish_job.blood`), singleflight (`singleflight.blood`), admission (`leases.blood`), sessions (`session.blood`, `fork_policy.blood`, `snapshot_job.blood`), library bundles (`bundle.blood`), the remote client (`remote.blood`), the cache server (`server.blood`), distributed shard compilation (`shard_client.blood`, `shard_worker.blood`) and `vein watch` (`watch.blood`). | `vein-core`, `vein-sys`, Blood's `http` and `tls` packages |
| `vein-cli` | The `vein` command (`cli.blood`) and its reports. | all of the above |

## The store

The store root is `$VEIN_HOME`, or `$HOME/.cache/vein` when it is unset (`%LOCALAPPDATA%\vein` on Windows) (`store.blood`). The default needs an absolute base directory and never comes from the working directory; with no root, `vein blood` runs uncached. `StoreCategory` is the registry of its directories; opening the store uses a fast path that checks directory presence before creating missing categories from the registry, except `staging/` and `lib/`, which appear when first used:

| Directory | Contents |
| :--- | :--- |
| `blobs/` | Content-addressed objects at `blobs/<hex[0..2]>/<hex>`: outputs, stdout and stderr |
| `generations/` | Encoded generations (one stored compile result) named by their digest |
| `probes/` | For each cache key, the generations recorded under it |
| `sessions/` | Snapshots of a worktree's `.blood/store-main`, per session unit |
| `digest_cache/` | File-identity → digest records and indexes for the workspace and toolchain walks, and the compiler version record |
| `rss/` | The last 8 peak RSS values of each compile unit, in a file named by its unit id |
| `leases/` | Live admission leases |
| `locks/` | Flight locks, probe record locks, library bundle locks and the GC locks |
| `objs/` | The compiler's object cache (`BLOOD_OBJ_CACHE`) |
| `tmp/` | Staging for objects being ingested, output backups, and pending publish tickets |
| `staging/` | Unused leftover from earlier releases; misses now write the compiler output in place |
| `lib/` | Sealed library bundles (mode 0700) |
| `bin/` | On-demand Unix shim (`bin/vein-clang`) created when `VEIN_WORKERS` is active |
| `shards/` | On-demand worker shard cache index mapping shard keys to compiled object blobs |
| `worktrees/` | On-demand managed compiler DB directories (`worktrees/<hash>/store-main`) used via `BLOOD_DB` when `VEIN_FORK` is enabled |

A file-identity record is written only once the file has been still for 100 ms. When both its modification and change times have no sub-second part, as on a file system with whole-second stamps, it must be at least 2 s old.

Digests are 32-byte BLAKE3 values written as 64 lowercase hex characters. Canonical identities hash a schema version (`vein-2`) and a domain name before their fields (`digest.blood`, `model.blood`). Objects are written atomically (temporary file, then rename) and verified when read: a blob must hash to its name, a generation must re-encode to its digest (`store.blood`). Encoded records start with a magic string (`VEIN-GEN-2`, `VEIN-SESSION-1`, `VEIN-INDEX-1`), and live lease records with `VEIN-LEASE-2`. A generation holds only fields its digest covers: the unit, probe, reads, outputs, stdout, stderr and exit code.

Builds hold a shared lease on the store; `vein gc` takes it exclusively, so collection never runs underneath a build. A lock that fails for any reason other than another holder is reported at once as a store I/O error.

## Cache keys

A run is identified by two digests (`model.blood`, `driver.blood`):

- **Unit**: `UnitSpec { package, kind, emit, entry, target, toolchain }`, where `package` is the sorted list of package names in the workspace plus the working directory relative to the workspace root.
- **Probe**: `ProbeSpec { unit, args, env, toolchain }`, the key results are stored and looked up under.

### What goes into a probe

- **Arguments**, normalized: `cwd=<relative dir>` first, then every argument, with absolute paths inside the workspace rewritten as workspace-relative tokens. VEIN also appends `compiler-role=vein-driver|blood`, `daemon=<off|worktree|shared>` and the library bundle state (`exec.blood`). Test runs add `replay=every-verdict-vouched`.
- **Environment**: every `BLOOD_*` variable except `BLOOD_DAEMON`, plus a fixed list that can change a compile or its output (`CC`, `CFLAGS`, `LDFLAGS`, `CPATH`, `LIBRARY_PATH`, `SDKROOT`, the Apple deployment targets, `DEVELOPER_DIR`, `SOURCE_DATE_EPOCH`, `NO_COLOR`/`CLICOLOR*`/`FORCE_COLOR`/`TERM`/`COLUMNS`, `CI`, `TZ`, the Android SDK/NDK variables, `VEIN_EPHEMERAL`, `VEIN_DAEMON_PROFILE` and others; see `FIXED_ENV` in `invocation.blood`). Values are hashed, never stored.
- **Ancestor files**: any `blood-lint.json`, `workspace.blood`, `package.blood` or `package.lock` in a directory above the workspace root (`checkout.blood`).
- **Toolchain digest** (`toolchain.blood`): the compiler binary, `blood-dev` beside it, its `share/` tree, every standard-library store it can mount (versioned, `std-store.current` pointers and the stores they name, plain `std-store`), and the host C toolchain: the compilers and linkers named by `BLOOD_CC`, `BLOOD_RELEASE_CC`, `BLOOD_DEV_CC`, `BLOOD_LD` and `CC`, `cc`, `clang`, `ld`, `mold`, `ld.lld`, `ld.lld-16` to `ld.lld-23`, LLVM installs under `/usr/lib/llvm-*` and the newest `clang-N` on `PATH` (including Blood `0.0.30`'s AArch64 floor: Clang 18+ such as `clang-19`/`lld-19` on Linux arm64 and Apple Clang 17+ on macOS); on Linux, `ar`, `llvm-ar`, `objcopy` and `llvm-objcopy`; on macOS, the selected Xcode or Command Line Tools `clang`, `ld`, `libtool`, `libLTO.dylib` and SDK settings; and the libLLVM libraries Blood probes for, so installing, removing or changing one changes the digest (`host_tools.blood`). A per-toolchain index remembers file identities so unchanged files are not re-hashed; `vein toolchain prime` fills it ahead of time.

### What the workspace snapshot covers

The snapshot walks the workspace root, skipping `.git`, `.blood`, `.swarm-logs` and the store itself (`snapshot.blood`, `driver.blood`). For `build`, `check` and `lint` it hashes source files only: `*.blood`, `package.lock` and `blood-lint.json` (`is_source_name` in `oracle.blood`). For `test` it hashes every file, because tests may read anything in the workspace. Manifests (`package.blood`, `workspace.blood`) are always read and recorded, and the walk's tree digest is part of what a stored result must match.

## Classification and bypass

`classify` in `invocation.blood` decides whether a command is cacheable before anything is hashed:

- Only `build`, `check`, `test` and `lint` are cacheable.
- Each verb accepts a fixed set of flags. Any other flag, a missing flag value, `--pgo` other than `off`, an empty `--target`, more than one build entry, or `build --json` without `-o` makes the run a bypass. `--target` is accepted here and checked against the host below.

After classification, `cached_dispatch` declines (and so bypasses) when:

- the target is not the host's OS: only targets for the host OS are cacheable, and every other target (iOS, Android, WASM/WASI, another desktop OS, an unrecognized spelling) bypasses, as does a host build with `BLOOD_NATIVE_TARGET` set;
- an environment entry is not UTF-8, or `BLOOD_CC` does not name an executable file;
- a `BLOOD_*` variable points at inputs VEIN cannot trace (`BLOOD_DB`, `BLOOD_STD_STORE`, `BLOOD_SYSROOT`, `BLOOD_STD_SNAPSHOT`, `BLOOD_REPO_ROOT`, `BLOOD_PGO_GENERATE`, `BLOOD_PGO_USE`, `BLOOD_MUSL_SYSROOT`, `BLOOD_UPDATE_TEST_CTRL`, `BLOOD_LIBLLVM`, `BLOOD_LLVM_BIN`, `BLOOD_LLVM_DLL`, `BLOOD_TOOLCHAIN_REPO`, or any `BLOOD_PKG_*`);
- the directory is not inside a Blood package, an operand is outside the workspace or is another workspace, or an output (`-o`, `--emit-header`) would be written outside the workspace;
- the store is inside the workspace and not below a dot-directory, or the store lease is unavailable;
- a manifest names native link inputs the target reads, refers to a path outside the workspace, or pins a different toolchain (below).

A bypass runs the compiler with the original arguments and environment, inheriting the terminal, and stores nothing. `VEIN_LOG=1` prints the reason.

### Native link inputs and target OSes

Blood's `Ffi` manifest block has four `Link` blocks (`common`, `linux`, `macos` and `windows`), target-selected entries in `Ffi.links` (`Link { target: ..., ... }`), and `Ffi.archives`, and `Package` may declare `windows: Windows { icon: … }`. For a given target Blood merges `common` with the target OS's block and matching `Ffi.links` entries, and never reads the paths in the others; it only validates them as text. VEIN does not trace C sources, libraries, prebuilt archives, Windows icons or linker flags, so any of `c_sources`, `include_dirs`, `lib_dirs`, `ld_flags`, `c_flags`, `libs`, `frameworks`, `archives` or (on Windows) `icon` in a block or `Ffi.links` entry the compile reads makes the run a bypass (`manifest.blood`).

The target OS is the `--target` spelling's OS component when one is given (`linux`, `windows`, or a `darwin`/`macos` prefix, as in Blood's own target parser), otherwise the host OS. A run reaches the manifest checks only when that is the host's OS, so only `common`, the host's block, and matching or unlabelled `Ffi.links` entries count. An `Ffi.links` entry with a recognized non-host `target` selector is ignored for link checks; an unmodelled or ambiguous selector bypasses. The manifest's bytes are part of the snapshot, so editing an inactive block still changes the key.

### Manifests

`manifest.blood` reads each `package.blood` and `workspace.blood` in one tokenizer pass into typed facts: the toolchain pin, the native link fields with the OS block they sit in, the string values, and the top-level `name` and `entry`. A field is a word followed by `:`, with any whitespace or `//` comments between them, so layout never hides one, and text inside a comment or string is never a field.

The run bypasses when a link field counts for the target, when a string points outside the workspace, or when the pin does not match (below). A manifest with syntax outside the model also bypasses, and the note names what was found: a raw, prefixed or block string, a multi-line string, an escape sequence, interpolation, an unknown token, a duplicate or non-string `toolchain`, or unbalanced braces.

### Toolchain pins

Blood's toolchain dispatcher runs a different installed compiler (`~/.blood/toolchains/v<pin>/blood`) unless the pin equals the version the running binary was built as. That other compiler is not part of VEIN's toolchain digest, so VEIN must know whether the pin matches:

- `BLOOD_TOOLCHAIN=local` makes Blood run in place; VEIN then ignores manifest pins.
- `BLOOD_TOOLCHAIN=X.Y.Z` must equal the compiler's version, or the run bypasses.
- Otherwise every `toolchain:` pin in the workspace's manifests must equal it. An empty `BLOOD_TOOLCHAIN` counts as unset, as it does for Blood.

The compiler's version is the `X.Y.Z` in the first line of `<compiler> --version` (`blood 0.0.19 (#…, store vintage #…)`). VEIN runs that command from `/` with `BLOOD_TOOLCHAIN=local`, so the binary answers for itself instead of dispatching, and only when a pin needs it. The answer is recorded in `digest_cache/versions/` under the compiler's path and file identity (size, modification and change times, inode, device) and re-probed when the file changes (`toolchain.blood`).

## One invocation

`run_blood` in `driver.blood`:

1. **Classify.** Bypass now if the command is not cacheable.
2. **Lease the store** and discover the checkout (nearest `workspace.blood`, else `package.blood`).
3. **Bootstrap (cold store only).** When the store has no generations, no remote is configured, `VEIN_WORKERS` is unset and the toolchain has not been hashed before, VEIN starts the compile right away and hashes the toolchain while the compiler runs, then claims the real key. This is the `overlap=` figure in `VEIN_LOG`.
4. **Prepare.** Hash the toolchain, snapshot the workspace, run the manifest checks, gather the environment and arguments, and compute the unit and probe.
5. **Look up locally.** Pending publish tickets are finished first. Each generation recorded under the probe is loaded, checked (see [Replay validation](#replay-validation)) and, if it passes, replayed: **hit**.
6. **Singleflight.** Take the probe's flight lock. If another process holds it, wait for it, then look up again: **coalesced**.
7. **Remote.** If `VEIN_REMOTE_URL` is set, pull the probe, its generations and their blobs, verify them and replay: **remote-hit**.
8. **Lock the outputs.** Take per-path output locks for every file the build will write (waiting up to `VEIN_OUTPUT_LOCK_MS`, default 30 minutes). If another build wrote them in the meantime, look up again.
9. **Compile (miss).** Restore a stored session into the worktree if the fork policy allows it, take an admission lease, wire `VEIN_WORKERS` shard compilation if configured, copy any existing output aside, and run the compiler so it writes the planned `-o` path directly. A native directory watch (inotify on Linux, FSEvents on macOS, ReadDirectoryChanges on Windows) records unexpected creates, writes and deletes during the compile. The watch is drained while the compiler runs so a burst of writes under `.blood` cannot overflow the notify buffer. Paths under a dot-directory such as `.blood` are ignored, compiler stage directories beside the output are ignored, Blood atomic-write siblings named `.<leaf>.blood-tmp-<pid>-<n>` are ignored, a late macOS or Windows notification for a path whose mark has not changed since the watch started is ignored, and a file that appears at the workspace root still counts as a change. If the notify buffer overflows anyway, VEIN compares the workspace listing taken before the compile with the listing afterward. The macOS watch waits for FSEvents to deliver before that decision. A failed compile restores the copied output.
10. **Publish.** Capture the outputs into a ticket under `tmp/`, then start a detached `vein __publish` child with standard input, output and error closed. The child streams each output in a single pass for hashing and staging/ingest into the CAS store, writes the blobs, records the generation and updates the probe index. `VEIN_SYNC_SNAPSHOT=1` keeps publish and the `.blood` snapshot on the calling process. A later `vein` command that needs the store finishes any unfinished ticket itself. Ticket files are written with atomic rename. Async publish and async snapshot converge `origin/main` and `oss/main` behavior behind per-worktree locks and ticket handoff. If `VEIN_REMOTE_WRITE=1`, the miss waits for publish and then pushes the generation.

What is never stored, even though the run is a miss:

- a compile that exits non-zero (`failure is not cached`);
- a test run unless Blood reported that every verdict was reused (nothing executed, failed or refused, and not `--list`), because VEIN cannot see what a test read (`receipt.blood`);
- a compile during which a traced input, the toolchain, a directory in or above the workspace, or the library bundle changed;
- a compile whose output name could not be determined or whose output was not locked for the whole compile.

If an output, stdout or stderr contains the workspace's absolute path, the generation records the root path as an input, so it only replays into a checkout at that same path.

## Replay validation

A stored generation is replayed only if all of these hold (`driver.blood`, `validate.blood`, `oracle.blood`, `store.blood`):

- It decodes and re-encodes to the digest it is stored under, and names the expected unit and probe.
- Its exit code is 0, it read the same workspace tree that was just snapshotted, and its outputs fill exactly the output slots this build plans: no output for `check`, `test` or `lint`, and for `build` only the `-o`/`--emit-header` paths or the default output name for the entry.
- Every recorded read still matches: file digests and the workspace tree digest against the live snapshot (no other tree read is answered), root paths.
- Every blob it needs exists. Output blobs are copied into staging and re-hashed before anything is installed; stdout and stderr are re-hashed when read.
- Outputs are installed by atomic rename after all of them were staged, and only under the output locks.

If VEIN had to wait for another build's output locks, or the workspace changed between a remote pull and its install, it discards the staging and prepares again.

## Concurrency

### Singleflight

Each probe has a flight lock at `locks/flight-<probe>` (`singleflight.blood`). The first process to take it compiles; others wait for it (up to 30 minutes) and then replay the result as **coalesced**. In the benchmark, four worktrees building the same commit from cold produced one miss and three coalesced runs.

### Admission

Before compiling, VEIN asks for a lease in `leases/` sized by the unit's predicted peak RSS: the largest peak recorded in `rss/` (last 8), or 1 GiB for a compile with no history (`sched.blood`, `leases.blood`). With no other live lease it is admitted at once, even if it is larger than the limit, and then runs alone. Beside other leases it waits while the host is squeezed (critical pressure, little available memory, or heavy swapping), while the CPU slots are taken, or while its predicted peak does not fit both under the limit together with the reserved memory and in the memory available now. The limit and the CPU slots come from the host, optionally capped by `VEIN_MEM_LIMIT`. A process waits up to 10 minutes for admission; if it is not admitted, the compiler is not started. A held lease whose record cannot be read blocks admission until its owner exits.

Host memory comes from `/proc/meminfo` and `/proc/pressure/memory` (PSI) on Linux, and from `sysctl` (`hw.memsize`, `vm.swapusage`, `kern.memorystatus_vm_pressure_level`) and `vm_stat` on macOS (`memory.blood`). If they cannot be read, VEIN assumes 4 GiB total, 1 GiB available and elevated pressure. `vein doctor` prints both the snapshot and the resulting budget.

## Sessions and forking

When `VEIN_FORK` is enabled (`1` or `auto`), VEIN passes a per-worktree managed database directory outside the checkout (`$VEIN_HOME/worktrees/<hash>/store-main`) via `BLOOD_DB` (falling back to `.blood/store-main` for older compilers or in-checkout stores), snapshots it into `sessions/`, and restores it into a worktree that has none so a new worktree's first miss starts from another worktree's compiler state instead of from nothing (`session.blood`).

- A session belongs to a session unit: the package names, the digests of all manifests and `package.lock`, and the compiler role. VEIN keeps the 3 newest per unit.
- Restoring picks the kept session that shares the most source files with the worktree, and needs at least 2 (`select_fork_base` in `validate.blood`). It never touches a worktree that already has a live `.blood/store-main`.
- `VEIN_FORK=0` never snapshots or restores, `VEIN_FORK=1` always does, `VEIN_FORK=auto` snapshots only after compiles of 1.5 s or more, and the unset default is never (`fork_policy.blood`). `VEIN_EPHEMERAL` (set and not `0`) disables both. `lint` never restores.
- A due snapshot runs in a detached `vein __snapshot` child so the foreground miss can return after the compiler exits. `VEIN_SYNC_SNAPSHOT=1` keeps publish and the snapshot on the calling process. The miss path and the snapshot child share a per-worktree lock. The child copies `.blood/store-main` under that lock, releases it, and then writes the session from the copy, so a follow-up build is not held for the rest of the snapshot. If the worktree sources changed before the copy, the child drops the stale ticket (`snapshot_job.blood`).
- A run that restored a session is logged as `miss forked`.

## Watch pre-warm

`vein watch` polls source and manifest stamps (default 50 ms). The first poll can settle immediately. Each settled change starts a cacheable build; a newer edit stops the in-flight pre-warm and starts the latest one. The pre-warm uses the same single-flight lock as `vein blood`, so a foreground build of the same key coalesces onto it or hits once the result is stored (`watch.blood`).

## Library bundles

With `vein-blood-driver`, `vein toolchain prime --deps` asks the driver to seal the workspace's locked packages into a library bundle in `$VEIN_HOME/lib` (`blood build --lib-bundle <dir>`, under a flight lock). Later builds pass the bundle to the driver through `VEIN_LIB_BUNDLE_ROOT`, and its state (the sealed directories and manifests) is part of the key (`bundle.blood`, `exec.blood`). A bundle directory is used only if it is a real directory owned by you with mode 0700. `VEIN_LIB_BUNDLE=0` turns bundles off; stock `blood` never uses them. If the bundle changes while a compile runs, the result is not stored.

## Compiler and daemon

VEIN runs `VEIN_BLOOD_BIN` if set (a bare name is looked up on `PATH`, never in the working directory); otherwise `vein-blood-driver` beside the `vein` executable, then `~/.local/bin/vein-blood-driver` (both skipped with `VEIN_DRIVER=0`), then `blood` on `PATH` (`toolchain.blood`).

The daemon mode decides whether the compiler may use a resident daemon (`exec.blood`): `off`, `worktree` (one per worktree) or `shared` (one daemon for every worktree, which needs `vein-blood-driver`). `vein-blood-driver` defaults to `worktree` and stock `blood` to `off`. Stock Blood 0.0.22 refuses the daemon for `--release` builds, so a stock release miss always compiles in process. The driver daemon accepts `--release` builds and still refuses `--emit-ir` and `--pgo=use`. An unpressured `--release` daemon keeps the query session across emission while RSS stays inside `BLOOD_DAEMON_MAX_MB` (2048 MiB by default on `vein-blood-driver`), so the next 1-line edit reuses the warm std-store, session and query cache. `VEIN_DAEMON=shared|on|1|off|0` and `BLOOD_DAEMON` override the mode, `BLOOD_DAEMON=0` and `VEIN_NO_DAEMON=1` force it off, and the daemon is turned off when `CCC_OVERRIDE_OPTIONS`, `AGENT` or `COLUMNS` is set, because a resident daemon would not see them. Blood itself falls back to an in-process compile when the daemon cannot serve the request. The mode is part of the key. `vein daemon start|stop|status` passes `daemon <action>` to the compiler.

## Remote cache

`VEIN_REMOTE_URL` selects a remote (`remote.blood`):

- `file:///absolute/dir` uses a directory, for example on a shared volume.
- `http://` or `https://` uses a server such as `vein serve`. A plain `http://` URL that is not on loopback (`localhost`, `127.0.0.0/8`, `::1`) is refused unless `VEIN_REMOTE_ALLOW_INSECURE_HTTP=1`, and the token is sent over it only with `VEIN_REMOTE_ALLOW_INSECURE_TOKEN=1`.
- `VEIN_REMOTE_TOKEN` is sent as a bearer token. `VEIN_REMOTE_WRITE=1` enables uploads after a stored miss.

The HTTP protocol has three object kinds, each addressed by a 64-hex digest: `GET`/`PUT` `/v1/probes/<hex>`, `/v1/generations/<hex>` and `/v1/blobs/<hex>`, plus `HEAD` on blobs. A `404` is a miss. Size caps are 512 MiB per blob on download (64 MiB per blob upload to `vein serve`), 8 MiB per generation and 64 KiB per probe record.

On pull, a generation must decode, match its digest, name the requested probe, have exit code 0, satisfy the output contract and match the local inputs; each blob is re-hashed before it is written to the local store. The pulled result then goes through the same replay validation as a local hit. When a remote is unreachable, VEIN records the time and skips it for the next 15 seconds so later runs do not wait on it. Remote errors never fail a build; on a miss they appear as `remote: …` in the run's note.

## `vein serve`

`vein serve` runs the HTTP/1.1 server in `server.blood` over its own store directory (default `$VEIN_HOME/remote-server`):

- Routes: `GET`/`HEAD /v1/health` (`200 ok`), `GET`/`HEAD /v1/worker-info` (`200` with worker identity, or `503` when the host has no local `clang`), `POST /v1/compile-shard` (distributed shard compilation; `200` with object bytes, `400` on invalid wire header or disallowed flag, `422` on clang failure, `503` without local `clang`), `GET`/`PUT` on the three object routes, and `HEAD` on blobs. Other methods get `405`, unknown routes `404`, malformed digests `400`, chunked uploads `411` and oversized bodies `413` (64 MiB cap on blobs and shard requests).
- Uploads are verified before they are stored: a blob must hash to its name, a generation must decode, match its digest and reference only blobs the server already has (`409` otherwise), and a probe record may list only generations stored for that probe. Successful uploads answer `201`.
- Auth: with `--token` or `VEIN_SERVE_TOKEN` every route needs `Authorization: Bearer <token>`; with `VEIN_SERVE_WRITE_TOKEN` uploads (`PUT`) and shard compilation (`POST /v1/compile-shard`) need that token, while reads (`GET`, `HEAD`) accept either. Tokens are compared in constant time. Binding to anything other than loopback without a token is refused at startup. The bind host must be `localhost` or an IPv4 address.
- The server has no TLS; put it behind a TLS-terminating proxy for use across machines.

## Distributed shard compilation

When `VEIN_WORKERS` is set to a comma-separated list of `http://` or `https://` `vein serve` URLs, a cache miss can offload LLVM IR (`.ll`) compilation shards to matching workers (`shard_client.blood`, `shard_worker.blood`):

- **Discovery and matching.** Shard offload runs only when `BLOOD_CC` is already set. Blood 0.0.22 otherwise compiles IR with its own backend; injecting a Clang shim would change object code and the linked binary. Before launching the compiler, `apply_shard_workers` probes each worker's `GET /v1/worker-info` (`vein-worker-1|<os>|<arch>|<cpus>|<clang_digest>|<clang_version>`). Only workers whose `clang --version` first line matches the local compiler (`BLOOD_CC`) join the pool. `BLOOD_JOBS` is raised to `min(local_slots + remote_slots, 64)` and `VEIN_LOCAL_WEIGHT` is set to `local_slots`.
- **Auth.** Requests send `Authorization: Bearer <token>` using `VEIN_WORKERS_TOKEN`, falling back to `VEIN_REMOTE_TOKEN` when unset. Because `POST /v1/compile-shard` is a write route, use `VEIN_SERVE_WRITE_TOKEN` when the server configures a separate write token.
- **Platform shim behavior.**
  - On **Unix** (Linux and macOS), VEIN writes an executable shim at `$VEIN_HOME/bin/vein-clang` (`exec "$VEIN_SHARD_EXE" __shard-cc "$@"`) and sets `BLOOD_CC` to that shim while recording the real compiler in `VEIN_LOCAL_CC`. On Linux, Blood chooses the linker by looking for `ld.lld` beside the resolved compiler; the shim directory therefore gets the same sibling `ld.lld` so a `BLOOD_CC` Clang build stays byte-identical to stock `blood`. On **macOS**, if `VEIN_LOCAL_CC` is `/usr/bin/clang` and `SDKROOT` is unset, VEIN passes `SDKROOT=/` and `VEIN_SHARD_UNSET_SDKROOT=1` to preserve Blood's Clang driver selection and unsets `SDKROOT` before falling back to local `/usr/bin/clang`.
  - On **Windows**, Blood invokes `vein.exe` directly (`BLOOD_CC` points to the `vein` executable itself). When `vein` starts on Windows with `VEIN_MATCHED_WORKERS` set and `BLOOD_CC` equal to its own executable path, `vein_cli.run` dispatches straight to `run_shard_cc` without a shell shim.
- **Protocol and worker cache.** Eligible calls (`-c`, `-o <out>`, one `.ll` input, and only allowlisted codegen flags including `-fms-runtime-lib=dll` and `-faddrsig`) are hashed by IR bytes to split work deterministically between local execution (`VEIN_LOCAL_WEIGHT`) and remote workers (`4` weight per matched worker). Remote shards are posted to `POST /v1/compile-shard` with the `VEIN-SHARD-1` header carrying the sanitized `.ll` basename (so Linux ELF `STT_FILE` records stay byte-identical) and flags. The worker re-validates every flag against `is_safe_codegen_flag`, caches compiled objects in `shards/` and `blobs/` under a `vein-shard-v1` key (clang digest, `.ll` basename, flags and IR digest), and returns the `.o` bytes.
- **Local fallback.** Unmatched workers, non-shard or unsupported compiler arguments, local-bucket selections, network errors or non-200 responses all fall back transparently to `VEIN_LOCAL_CC`.

## Garbage collection and verification

`vein gc` (`store.blood`) holds the store exclusively. It removes unreferenced blobs older than 10 minutes and leftovers in `tmp/`. The size it compares with the cap covers blobs, generation and session records and `objs/`. While that is over the cap, it deletes generation and session records (and the blobs only they referenced) together with files in `objs/`, oldest modification time first, until the total is at 80% of the cap. Files in `objs/` younger than 10 minutes, or ending in `.lock`, are never deleted. It then prunes probe records whose generations are gone. The default cap is `VEIN_CAP`, else 20 GiB.

`vein verify` re-hashes every blob and checks every generation's digest and that the blobs it needs exist; it exits 1 if anything is corrupt or missing.

## Soundness, in one paragraph

A replay is allowed only when every input the compile could observe is either part of the key or re-checked against the live system, and the outputs are exactly the ones the build would write. Inputs VEIN cannot trace (custom native link inputs for the target, untraceable `BLOOD_*` paths, files outside the workspace, compilers it would not hash) make it step aside and run the compiler unchanged. On Windows, standard OS/SDK import libraries named in `libs` are traced through the hashed manifest and the Windows SDK toolchain digest. When in doubt, VEIN bypasses.
