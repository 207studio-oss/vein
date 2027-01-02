# CLI reference

```text
vein <command> [options]
```

This page is derived from `crates/vein-cli/src/cli.blood` (parsing and the built-in help), `crates/vein-runtime/src/invocation.blood` (what `vein blood` caches) and the report code beside them. `vein --help` prints the same commands and environment variables.

- [Commands](#commands)
- [Caching rules for `vein blood`](#caching-rules-for-vein-blood): [what is cached](#what-is-cached), [dispositions and `VEIN_LOG`](#dispositions-and-vein_log), [bypass reasons](#bypass-reasons), [results that are not stored](#results-that-are-not-stored)
- [Environment variables](#environment-variables)
- [Exit codes](#exit-codes)
- [`scripts/sync-driver.sh`](#scriptssync-driversh)

## Commands

| Command | Summary |
| :--- | :--- |
| [`vein blood <args...>`](#vein-blood) | Run the Blood compiler through the cache |
| [`vein doctor`](#vein-doctor) | Check host, compiler, daemon mode, library bundle, store and remote |
| [`vein status`](#vein-status) | Store contents, live leases and recorded memory peaks |
| [`vein du`](#vein-du) | Store disk usage per category |
| [`vein verify`](#vein-verify) | Re-hash the store offline; exit 1 on damage |
| [`vein gc [--cap SIZE] [--dry-run]`](#vein-gc) | Shrink the store to a size cap |
| [`vein serve [--bind ADDR] [--dir DIR] [--token TOKEN]`](#vein-serve) | Run the Warp Remote CAS server |
| [`vein toolchain prime [--deps]`](#vein-toolchain-prime) | Hash the toolchain now; optionally seal a library bundle first |
| [`vein daemon <start\|stop\|status>`](#vein-daemon) | Manage the resident compiler daemon |
| [`vein watch [--poll-ms N] -- <blood args...>`](#vein-watch) | Pre-warm the store after each settled edit |
| [`vein bench`](#vein-bench) | Measure cache behaviour on a generated project |
| `vein help`, `--help`, `-h` | Print the built-in help |
| `vein version`, `--version`, `-V` | Print `vein 0.2.1` |

Flags take their value as `--flag value` or `--flag=value`; an empty value is an error. Commands without options reject extra arguments.

### `vein blood`

```sh
vein blood <blood arguments...>
```

Runs the compiler with your arguments, serving the result from the cache when it can (see [Caching rules](#caching-rules-for-vein-blood)). Its standard output, standard error and exit code are the compiler's, or the replayed copies of them. If the store cannot be opened, or there is no [store root](#environment-variables), VEIN prints `vein: warning: cache disabled, <reason>` and runs the compiler uncached. An invalid `VEIN_MEM_LIMIT` or `VEIN_OUTPUT_LOCK_MS` exits 2 before the compiler starts. If VEIN cannot write the output it relays (for example, a full disk) and the compiler exited 0, the command exits 1; a non-zero compiler code is kept, and a closed pipe is not an error.

### `vein doctor`

Prints one line per check and exits 1 if any check is unusable. Warnings do not change the exit code. Tokens are printed as `***`.

| Line | Meaning |
| :--- | :--- |
| `host: <triple>, <n> cpus` | Host triple and CPU count |
| `memory: <available> available of <total>, swap <used>, pressure <normal\|warn\|critical>` | Live host memory; `(estimated: host memory could not be read)` when it falls back to defaults |
| `admission: <n> cpu slots, <size> headroom[, VEIN_MEM_LIMIT <size>]` | The budget concurrent compiles are admitted against. An invalid `VEIN_MEM_LIMIT` or `VEIN_OUTPUT_LOCK_MS` replaces it with the failure `settings: UNUSABLE, invalid <name>: …` |
| `compiler: <path> (<why>)` | The compiler VEIN will run: `(vein-blood-driver)`, `(chosen by VEIN_BLOOD_BIN)`, `(VEIN_DRIVER=0 skips vein-blood-driver)` or `(no vein-blood-driver was found beside the executable or in ~/.local/bin)` |
| `daemon: <off\|worktree\|shared> (<reason>)` | The daemon mode and why it was chosen |
| `library bundle: …` | `ready at`, `not created yet at … ; run vein toolchain prime --deps`, `unused, stock blood does not take one`, `unused, no store root; …`, or `disabled by VEIN_LIB_BUNDLE=0`; also `warning: unsafe library bundle …` and `warning: VEIN_LIB_BUNDLE_ROOT is not valid UTF-8; no library bundle is used` |
| `compiler version: <banner>` | The compiler's own `--version` line, asked with `BLOOD_TOOLCHAIN=local` so a pinned workspace cannot redirect it |
| `store: <root> (write, read, delete ok)` | A probe object was written, read back and deleted |
| `remote: <endpoint> (read-only\|read-write, token set\|no token)` and `remote health: …` | Remote configuration and a `/v1/health` request (or a directory listing for `file://`). A `file://` remote uses no token. A failed request prints `warning: unreachable` without the transport error, which can repeat the URL |

Failing lines read `compiler: UNUSABLE, …`, `daemon: UNUSABLE, …` (for example `VEIN_DAEMON=on` without `vein-blood-driver`) `settings: UNUSABLE, …`, `store: UNUSABLE at …` or `store: UNUSABLE, no store root; set HOME or VEIN_HOME`.

### `vein status`

```text
store: <root>
blobs         <count> <size>
generations   …
probes        …
sessions      …
digest_cache  …
rss           …
leases        …
locks         …
objs          …
tmp           …
staging       …
lib           …
live leases: <n>
  <family> <size>, <n> cpu
rss peaks: <n>
  <unit>  max <size> over <samples> samples
```

There is one line for each store directory, with the number of files in it and their total size.

### `vein du`

The same store directories as `vein status`, each with its size in bytes and in human units, then a `total` line that sums them.

### `vein verify`

Re-hashes every blob and checks every generation's digest and that the blobs it needs exist. Prints `corrupt: <path>` and `missing: <digest>` for each problem, then `checked <n> blobs and <m> generations: <c> corrupt, <k> missing`. Exits 1 if anything is corrupt or missing. A generation written in an older format is reported as corrupt until `vein gc` removes it.

### `vein gc`

```sh
vein gc [--cap SIZE] [--dry-run]
```

Removes unreferenced blobs older than 10 minutes and leftovers in `tmp/`. The size compared with the cap covers blobs, generation and session records and `objs/`. While it is over the cap, the oldest of those records (with the blobs only they referenced) and files in `objs/` are deleted, until the total is at 80% of the cap. Files in `objs/` younger than 10 minutes, or ending in `.lock`, are never deleted. Prints `removed <n> records and <m> blobs` and `cap <cap>, size <before> -> <after>`; a file removed from `objs/` counts as a record. With `--dry-run` it lists each `would remove record|blob <path>` and changes nothing.

The cap is `--cap`, else `VEIN_CAP`, else 20 GiB. Sizes are binary and case-insensitive: a plain number of bytes, or a number followed by `b`, `k`/`kb`/`kib`, `m`/`mb`/`mib`, `g`/`gb`/`gib` or `t`/`tb`/`tib` (`k` = 1024).

### `vein serve`

```sh
vein serve [--bind HOST:PORT] [--dir DIR] [--token TOKEN]
```

| Option | Default |
| :--- | :--- |
| `--bind` | `127.0.0.1:7878`. The host must be `localhost` or an IPv4 address. |
| `--dir` | `$VEIN_HOME/remote-server`. With `--dir`, the server needs no store root |
| `--token` | `VEIN_SERVE_TOKEN`. `--token` is visible in `ps`; prefer the variable. |

Starts the HTTP/1.1 cache server and prints `vein: serving <dir> on http://<host>:<port> (<auth>)`. With a token, every route, including `/v1/health` and `/v1/worker-info`, needs `Authorization: Bearer <token>`. Set `VEIN_SERVE_WRITE_TOKEN` to require a separate token for uploads (`PUT`) and distributed shard compilation (`POST /v1/compile-shard`); reads (`GET`, `HEAD`) then accept either token. When `clang` (or a versioned `clang-N`) is available on the host, the server also advertises its worker identity on `GET /v1/worker-info` and compiles eligible LLVM IR shards on `POST /v1/compile-shard`. If `VEIN_SERVE_TOKEN` or `VEIN_SERVE_WRITE_TOKEN` is not valid UTF-8, the server does not start: it prints `vein: <variable> is not valid UTF-8` and exits 2. With `--token`, `VEIN_SERVE_TOKEN` is not read. Binding to a non-loopback address without a token is refused: `refusing to listen on <addr> without a token; set VEIN_SERVE_TOKEN` (exit 2). The server runs until it receives `SIGINT` or `SIGTERM`. Routes and verification are described in [ARCHITECTURE.md](ARCHITECTURE.md#vein-serve) and [Distributed shard compilation](ARCHITECTURE.md#distributed-shard-compilation).

### `vein toolchain prime`

```sh
vein toolchain prime [--deps]
```

Hashes the compiler's toolchain now and saves the summary, so the next build does not have to:

```text
toolchain: <64-hex digest>
entries: <n>, re-hashed: <m>, saved: yes
time: <duration>
```

It exits 1 with `not saved: …` when a toolchain file changed too recently to be trusted. A compile relinks the standard library's files, so the next lookup hashes them again: prime after building, not before.

`--deps` first seals the locked packages of the workspace in the current directory into a library bundle at `$VEIN_HOME/lib` (needs `vein-blood-driver`), printing `library bundle: <path>`, `bundle time: …, coalesced: yes|no` and the driver's `lib-bundle:` lines, then primes the toolchain. If sealing fails it prints `library bundle: not sealed …`, still primes, and exits 1. A `VEIN_LIB_BUNDLE_ROOT` that is not UTF-8 fails the same way, without running the compiler. Priming the bundle also fails when any other environment entry is not UTF-8.

### `vein daemon`

```sh
vein daemon start|stop|status
```

Runs `<compiler> daemon <action>` with the daemon enabled, for this worktree or, with `VEIN_DAEMON=shared` and `vein-blood-driver`, for the shared daemon. Exit code is the compiler's, or 1 if it exited 0 and its output could not be written (a closed pipe is not an error). It fails when an environment entry is not UTF-8.

### `vein watch`

```sh
vein watch [--poll-ms N] -- <blood args...>
```

Polls the workspace's source and manifest stamps every `N` ms (default 50, range 1 to 60000). The first poll can settle immediately, so `vein watch` starts a pre-warm as soon as it launches. After that it runs again after each edit whose stamps stayed unchanged for one poll, skipping content it has already built. Each run is a real cacheable build in the workspace: it writes the `-o` file and uses CPU. When a newer edit arrives while a pre-warm is still compiling, `vein watch` stops that stale compile and starts the latest one. A foreground `vein blood` for the same input joins the in-flight pre-warm through the store's single-flight lock; if the pre-warm has already finished, the foreground command is a cache hit. It prints `vein watch: cycle <n>: <disposition>, exit <code>, <ms> ms` or `vein watch: cycle <n>: not run: <reason>`. The arguments must be cacheable (see [below](#what-is-cached)). Ctrl-C stops it with exit 0. `vein watch` and `vein bench` run under a small supervisor that stops the whole process group. `vein watch` keeps your `TMPDIR`, so it uses the same compiler daemon as your own builds.

Typical loop:

```sh
vein watch -- build
# edit sources; watch pre-warms the new key
vein blood build    # hit once the pre-warm has stored the result
```

### `vein bench`

Generates a 41-file, 361-function Blood project in a temporary directory and measures VEIN against plain `blood` with the compiler VEIN would use, 6 samples per row, alternating which goes first. Rows: warm hit, zero-cache misses into an empty store (with and without a primed toolchain), a hit from a second worktree, remote cache hits on an empty local store from a `file://` remote and from `vein serve`, a one-file edit, a `vein watch` pre-warmed edit, and fresh edited worktrees under each `VEIN_FORK` policy. It prints the load average (with a warning when it exceeds the CPU count), medians and ranges, per-pair differences and ratios, then either `checks: every hit and miss had the expected disposition; every hit was byte-identical` (exit 0) or one `FAILED …` line per problem (exit 1). It works in a private scratch `TMPDIR` that is removed afterwards. Interrupting it exits 128 plus the signal number (130 for `SIGINT`, 143 for `SIGTERM`).

## Caching rules for `vein blood`

### What is cached

Only these subcommands are cacheable. Global flags may come before the subcommand: `--color V`, `--format V`, `--json`, `--no-color`, `--all-errors`, `--frozen`, `--offline`.

| Subcommand | Flags that take a value | Switches |
| :--- | :--- | :--- |
| `build` | `-o`, `--emit` (`exe`, `dylib`, `cdylib`, `staticlib`), `--opt`, `--lto`, `--pgo` (only `off`), `--emit-header`, `--rt-prefix`, `--state-type`, `--symbols`, `--wasm-stack-size`, `--target` (the host's OS only) | `--dev`, `--release`, `--asan`, `--tsan`, `--ubsan`, `--export-rt`, `--frozen`, `--offline` |
| `check` | none | `--frozen`, `--offline` |
| `test` | `-k`, `--tag`, `--skip-tag`, `--engine`, `--timeout`, `--slowest`, `--trials`, `--shrink-probes` | `--exact`, `-x`, `--fail-fast`, `--all-reaching`, `--list`, `--dev`, `--release`, `--guard` (also `--guard=…`), `--asan`, `--tsan`, `--ubsan`, `--show-output`, `--frozen`, `--offline` |
| `lint` | `--entry` | `--dead`, `--dry-run`, `--frozen`, `--offline` |

Positional arguments are allowed (one entry at most for `build`) and must stay inside the workspace. `build --json` needs `-o`, because the output name cannot be recovered from JSON output. Everything else, including `blood run`, `blood lint --fix`, `blood pkg …` and any unlisted flag, is a bypass.

Only targets for the host OS are cacheable. A `--target` for any other OS (iOS, Android, WASM/WASI, another desktop OS) or a spelling that names no OS VEIN recognizes bypasses the cache.

### Dispositions and `VEIN_LOG`

| Disposition | Meaning |
| :--- | :--- |
| `hit` | A verified result from the local store was replayed |
| `coalesced` | Another process was building the same key; VEIN waited and replayed its result |
| `remote-hit` | A verified result was pulled from `VEIN_REMOTE_URL` and replayed |
| `miss` | The compiler ran; its result was stored unless the note says otherwise. `miss forked` means a stored compiler session was restored into the worktree first |
| `bypass` | The compiler ran unchanged and nothing was stored |

With `VEIN_LOG=1`, each run prints one line on standard error:

```text
vein: <disposition>[ forked] total=<ms>ms toolchain=<ms>ms inputs=<ms>ms admit=<ms>ms compile=<ms>ms publish=<ms>ms hydrate=<ms>ms snapshot=<ms>ms overlap=<ms>ms exit=<code>[ (<note>)]
```

`toolchain` and `inputs` are hashing time, `admit` the wait for an admission lease, `hydrate` and `snapshot` session restore and save, and `overlap` the toolchain hashing that ran beside the compile on a cold store.

### Bypass reasons

The note on a `bypass` line is one of:

| Note | Cause |
| :--- | :--- |
| `not a cacheable subcommand` | Not `build`, `check`, `test` or `lint` |
| `unsupported flag: <flag>`, `unsupported value for <flag>`, `flag is missing its value: <flag>` | See [What is cached](#what-is-cached) |
| `more than one entry`, `output name is not recoverable from --json` | `build` restrictions |
| `<NAME> points at inputs VEIN cannot trace` | One of `BLOOD_DB`, `BLOOD_STD_STORE`, `BLOOD_SYSROOT`, `BLOOD_STD_SNAPSHOT`, `BLOOD_REPO_ROOT`, `BLOOD_PGO_GENERATE`, `BLOOD_PGO_USE`, `BLOOD_MUSL_SYSROOT`, `BLOOD_UPDATE_TEST_CTRL`, `BLOOD_LIBLLVM`, `BLOOD_LLVM_BIN`, `BLOOD_LLVM_DLL`, `BLOOD_TOOLCHAIN_REPO`, or any `BLOOD_PKG_*` variable is set |
| `the target is not this host's operating system: <target>` | See [What is cached](#what-is-cached) |
| `BLOOD_NATIVE_TARGET retargets the host build` | A host build with `BLOOD_NATIVE_TARGET` set |
| `BLOOD_CC does not name an executable file` | `BLOOD_CC` is a relative path, or resolves to no executable |
| `environment entry <name> is not valid UTF-8` | VEIN cannot key it. The compiler still receives it byte for byte |
| `not inside a Blood package`, `working directory is outside the workspace` | No `workspace.blood` or `package.blood` above the directory |
| `operand is outside the workspace: <arg>`, `operand is another workspace: <arg>`, `output is outside the workspace: <path>` | Paths VEIN cannot trace or would write outside the checkout |
| `native link inputs are not traced (<field>:)` | A manifest declares `c_sources`, `include_dirs`, `lib_dirs`, `ld_flags`, `c_flags`, `libs`, `frameworks`, `archives` or (on Windows) `windows: Windows { icon: … }` in `common`, in the target OS's block, or in an `Ffi.links` entry (`Link { target: ..., ... }`) matching the target OS (or without a recognized non-host `target`). Blocks and `Ffi.links` entries for other OSes are ignored. On Windows, a `libs` list of standard OS/SDK import libraries such as `ntdll` is traced with the Windows SDK toolchain digest and does not bypass |
| `manifest refers outside the workspace: <value>` | A manifest string with `..` or an absolute path that leaves the workspace |
| `manifest pins another toolchain (<pin>, the compiler reports <version>)` | A `toolchain:` pin differs from the compiler's own `--version`; Blood would run a different compiler |
| `BLOOD_TOOLCHAIN names another version` | `BLOOD_TOOLCHAIN=X.Y.Z` differs from the compiler's version |
| `the VEIN store is inside the workspace and not below a dot-directory: <path>` | Move `VEIN_HOME`, or put it under a dot-directory |
| `store lease unavailable` | `vein gc` holds the store |
| `cannot trace inputs`, `unsupported file in inputs: <path>`, `cannot read: <path>`, `manifest is not UTF-8: <path>` | The workspace walk failed or met a file type it does not hash |

### Results that are not stored

A `miss` whose note is one of these ran the compiler but stored nothing:

| Note | Cause |
| :--- | :--- |
| `failure is not cached` | The compiler exited non-zero |
| `not every test verdict was reused, so the run is not replayable` | `test` executed, failed or refused tests, or listed them |
| `inputs changed while the compiler ran`, `the toolchain changed while the compiler ran`, `a file above the workspace changed while the compiler ran`, `the library bundles changed while the compiler ran` | Something VEIN traced changed during the compile |
| `not stored: …` | The output name or lock could not be established, an output contained its staging path, or a store write failed |
| `… remote: <error>` | Appended when the remote could not be reached or rejected an upload; the build itself is unaffected |

## Environment variables

### VEIN

| Variable | Effect |
| :--- | :--- |
| `VEIN_HOME` | Store directory (default `~/.cache/vein`; on Windows `%LOCALAPPDATA%\vein`, else `.cache\vein` in the home directory). The defaults need an absolute base directory. With none, there is no store root: `vein blood` runs uncached, `serve` needs `--dir`, and `status`, `du`, `verify`, `gc`, `toolchain prime` and `watch` exit 1 with `vein: no store root; set HOME or VEIN_HOME` |
| `VEIN_BLOOD_BIN` | Compiler to run. Default: `vein-blood-driver` beside the `vein` executable, then in `~/.local/bin`, then `blood` on `PATH`. A bare name is looked up on `PATH`; the working directory is never searched |
| `VEIN_DRIVER=0` | Skip `vein-blood-driver` in that default |
| `VEIN_DAEMON` | `shared`, `on` (or `1`) or `off` (or `0`). Default: one daemon per worktree with `vein-blood-driver`, none with stock `blood`. `shared` serves all worktrees, one build at a time. `on` and `shared` need `vein-blood-driver` and fail without it. With it, `BLOOD_DAEMON=0` always wins. Stock Blood 0.0.22 does not run `--release` builds in the daemon. `vein-blood-driver` does, and keeps the query session across `--release` emission while RSS stays inside `BLOOD_DAEMON_MAX_MB` (2048 MiB by default) |
| `VEIN_DAEMON_SHARED=1` | Same as `VEIN_DAEMON=shared` |
| `VEIN_DAEMON_PROFILE` | Passed to the compiler and part of the key; with a shared daemon and value `1`, `vein-blood-driver` adds `--self-profile` |
| `VEIN_LIB_BUNDLE=0` | Build without the library bundle |
| `VEIN_LIB_BUNDLE_ROOT` | Library bundle directory (default `$VEIN_HOME/lib`). Used only if it is a real directory, yours, mode 0700. `toolchain prime --deps` always seals `$VEIN_HOME/lib` |
| `VEIN_LOG=1` | Print the [one-line summary](#dispositions-and-vein_log) on standard error |
| `VEIN_WORKERS` | Comma-separated `http://` or `https://` `vein serve` URLs for distributed LLVM IR shard compilation on cache misses. Workers are used only when `BLOOD_CC` already names the compiler Blood will invoke, and only when their `clang --version` matches that compiler. Without `BLOOD_CC`, Blood 0.0.22 keeps its own IR backend and VEIN leaves the compile unchanged so the binary stays byte-identical. On Linux the Clang shim keeps the compiler's sibling `ld.lld`, so Blood links with the same LLD as stock `blood`. Unmatched workers, unsupported flags and failed requests fall back to local compilation |
| `VEIN_WORKERS_TOKEN` | Bearer token for `VEIN_WORKERS` requests; falls back to `VEIN_REMOTE_TOKEN` when unset. Use the server's `VEIN_SERVE_WRITE_TOKEN` when a separate write token is configured |
| `VEIN_FORK` | `0` never, `1` always reuse another worktree's `.blood`, `auto` saves after compiles of 1.5 s or more and refreshes an existing session only after compiles of 10 s or more; unset: never |
| `VEIN_SYNC_SNAPSHOT=1` | Finish CAS publish and the `.blood` session snapshot before `vein blood` exits. Unset: after a miss, VEIN starts a detached `vein __publish` child, and when a snapshot is due a detached `vein __snapshot` child, with standard input, output and error closed, so a piped caller is not held open. A later command that needs the store finishes any unfinished publish ticket. The snapshot child takes the worktree lock, skips the snapshot if the sources changed again, and never writes a half-finished session into the store |
| `VEIN_NO_DAEMON=1` | Force the compiler daemon off. Wins over `BLOOD_DAEMON=1` and `VEIN_DAEMON` |
| `VEIN_AUTO_JOBS` | `0`, `off` or `false` disables automatic `BLOOD_JOBS` sizing. Otherwise, when `BLOOD_JOBS` is unset, VEIN sets `BLOOD_JOBS` to the host CPU slots divided by active compile leases |
| `VEIN_OBJ_CACHE` | `0`, `off` or `false` disables automatic `BLOOD_OBJ_CACHE` wiring. Otherwise, when `BLOOD_OBJ_CACHE` is unset (and not `VEIN_EPHEMERAL`), VEIN points `BLOOD_OBJ_CACHE` at `$VEIN_HOME/objs` so cold worktrees and new commits reuse unchanged `.o` shards |
| `VEIN_EPHEMERAL` | Set and not `0`: a throwaway run; no compiler state is restored or saved for reuse |
| `VEIN_OUTPUT_LOCK_MS` | How long to wait for another build of the same output (default 1800000). If it stays locked, the build fails without running the compiler. A value that is not a whole number makes `vein blood` exit 2 |
| `VEIN_CAP` | Default size cap for `vein gc` |
| `VEIN_MEM_LIMIT` | Memory limit for admitting concurrent compiles (same size syntax as `--cap`). An invalid value makes `vein blood` exit 2 |
| `VEIN_REMOTE_URL` | `file:///dir`, `http://host:port` or `https://…` remote cache |
| `VEIN_REMOTE_WRITE=1` | Also upload to the remote cache |
| `VEIN_REMOTE_TOKEN` | Bearer token for the remote cache; to upload to a server with a write token, use that one |
| `VEIN_REMOTE_ALLOW_INSECURE_HTTP=1` | Allow a plain `http` remote that is not on loopback |
| `VEIN_REMOTE_ALLOW_INSECURE_TOKEN=1` | The same, and also send `VEIN_REMOTE_TOKEN` over it |
| `VEIN_SERVE_TOKEN` | Token for `vein serve` |
| `VEIN_SERVE_WRITE_TOKEN` | Separate token for uploads to `vein serve`; reads accept either token |

### Blood and toolchain variables VEIN reads

| Variable | Effect |
| :--- | :--- |
| `BLOOD_*` | Every `BLOOD_*` variable except `BLOOD_DAEMON`, `BLOOD_JOBS` and `BLOOD_OBJ_CACHE` is part of the cache key. The untraceable ones listed under [Bypass reasons](#bypass-reasons) force a bypass |
| `BLOOD_JOBS` | Not part of the key. When unset (and `VEIN_AUTO_JOBS` is not disabled), VEIN sizes it from admission CPU slots and active compile leases |
| `BLOOD_OBJ_CACHE` | Not part of the key. When unset (and neither `VEIN_OBJ_CACHE=0` nor `VEIN_EPHEMERAL` is set), VEIN points it at `$VEIN_HOME/objs` |
| `BLOOD_TOOLCHAIN` | `local`: manifest pins are ignored, as Blood ignores them. `X.Y.Z`: must equal the compiler's version. Empty: same as unset |
| `BLOOD_NATIVE_TARGET` | When set, a host build bypasses the cache |
| `BLOOD_DAEMON` | Not part of the key. A value other than `1` turns the daemon off; VEIN sets it for the compiler from the daemon mode |
| `BLOOD_CC`, `BLOOD_RELEASE_CC`, `BLOOD_DEV_CC`, `BLOOD_LD`, `CC` | The programs they name are hashed into the toolchain digest, along with the host's own compilers, linkers, archive and object tools and libLLVM (see [ARCHITECTURE.md](ARCHITECTURE.md#what-goes-into-a-probe)). A `BLOOD_CC` that names no executable bypasses the cache |
| `DEVELOPER_DIR` | On macOS, selects the Xcode tools that are hashed |
| `CCC_OVERRIDE_OPTIONS`, `AGENT`, `COLUMNS` | Turn the resident daemon off, because a daemon would not see them |
| `TMPDIR` | Scratch space for child process output (default `/tmp`). `vein bench` gives its children a private directory inside it |

Other variables in the key include `CC`, `CFLAGS`, `LDFLAGS`, `CPATH`, `C_INCLUDE_PATH`, `LIBRARY_PATH`, `SDKROOT`, `SOURCE_DATE_EPOCH`, `TZ`, `TERM`, `NO_COLOR` and the Apple and Android SDK variables; see `FIXED_ENV` in `crates/vein-runtime/src/invocation.blood`.

## Exit codes

| Command | Exit code |
| :--- | :--- |
| `vein blood` | The compiler's exit code (or the replayed one); 127 if no compiler was found; 2 for an invalid `VEIN_MEM_LIMIT` or `VEIN_OUTPUT_LOCK_MS`; 1 if it could not be run, VEIN failed around it (for example, admission or a held output lock), or its output could not be written after it exited 0 |
| `vein doctor`, `status`, `du`, `verify`, `gc`, `toolchain prime` | 0, or 1 if a check failed or there is no store root |
| `vein serve` | 0 after `SIGINT`/`SIGTERM`; 2 for a refused configuration (no token on a non-loopback address, bad address, a token variable that is not UTF-8); 1 for runtime errors |
| `vein daemon` | The compiler's exit code; 1 on error, or if its output could not be written after it exited 0 |
| `vein watch` | 0 on success or when stopped by a signal, 1 on failure |
| `vein bench` | 0 on success, 1 on failure, 128 plus the signal number when interrupted |
| Any command | 2 for a usage error (unknown command or flag, missing value, bad size or address) |

## `scripts/sync-driver.sh`

Builds `vein-blood-driver` for the Blood version on your `PATH`:

1. Reads the stock compiler's version and shallow-clones that tag (`v0.0.22`) of Blood.
2. Applies `patches/vein-driver.patch` with `git apply --3way`.
3. Builds `blood.drive.main` with the stock compiler. On Linux x86_64 the build sets `BLOOD_CPU=x86-64-v3` unless that variable is already set, matching the official Blood release. With PGO on, that is an instrumented build, `check .` over the compiler as training, and a rebuild with ThinLTO and the profile. It then has the new driver seal its standard library with `build --std-store`. Without `llvm-profdata` it builds a plain release driver, which compiles slower than stock `blood`.
4. Installs `vein-blood-driver` and `std-store/` into the install directory, replacing the previous ones.

| Variable | Default |
| :--- | :--- |
| `VEIN_INSTALL_DIR` | The repository root |
| `VEIN_STOCK_BLOOD` | `blood` on `PATH`, else `~/.blood/bin/blood` |
| `VEIN_BLOOD_TAG` | `v` + the version from `$VEIN_STOCK_BLOOD --version` |
| `VEIN_BLOOD_REPO` | `https://github.com/anomalyco/blood` |
| `VEIN_DRIVER_PATCH` | `patches/vein-driver.patch` |
| `VEIN_DRIVER_PGO` | `1` on macOS, `0` elsewhere; `0` skips ThinLTO and PGO. On Linux the script finds `llvm-profdata` from Clang, `PATH`, or a versioned `llvm-profdata-19` binary |

Install the driver beside `vein` or in `~/.local/bin` so VEIN finds it, and keep `std-store/` next to it.
