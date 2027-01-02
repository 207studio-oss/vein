<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/media/banner-light.svg">
  <img alt="VEIN: a content-addressed build cache for the Blood compiler" src="docs/media/banner-light.svg" width="100%">
</picture>

<br/>

[![CI](https://github.com/207studio-oss/vein/actions/workflows/ci.yml/badge.svg)](https://github.com/207studio-oss/vein/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-v0.2.1-c62a2f.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Blood 0.0.30](https://img.shields.io/badge/Blood-0.0.30-informational.svg)](https://github.com/anomalyco/blood/releases/tag/v0.0.30)
[![Platforms](https://img.shields.io/badge/platforms-Linux%20%7C%20macOS%20%7C%20Windows-informational.svg)](#requirements)
[![Benchmarks](https://img.shields.io/badge/benchmarks-178%20runs%2C%20byte--identical-brightgreen.svg)](docs/BENCHMARKS.md)

<p>
  <a href="#quickstart">Quickstart</a> &nbsp;·&nbsp;
  <a href="#measured-benchmarks">Benchmarks</a> &nbsp;·&nbsp;
  <a href="#warp-remote-cas-vein-serve">Warp Remote CAS</a> &nbsp;·&nbsp;
  <a href="#architecture">Architecture</a> &nbsp;·&nbsp;
  <a href="docs/CLI.md">CLI Reference</a> &nbsp;·&nbsp;
  <a href="#honest-caveats">Caveats</a>
</p>

**VEIN v0.2.1: a worktree, multi-agent and Warp Remote CAS build accelerator for Blood 0.0.30.**<br/>
*One compile per machine, or per team. Verified replay in milliseconds in every worktree, agent and CI runner.*

</div>

---

## Why VEIN?

> [!IMPORTANT]
> **VEIN v0.1.0 accelerates cache hits, not cold compiles.** It wins when a verified result already exists: in the local store (another worktree or an earlier run), in another process building the same commit (multi-agent coalescing), or on a Warp Remote CAS server. It does not make a zero-cache cold compile faster: that still runs the full compiler, and under VEIN it took **52.101 s** against **47.437 s** for stock `blood` (**+9.8%** first-miss cost).

Blood's compiler keeps its incremental state in each checkout's `.blood/` directory. That works for one developer in one checkout. It does not help when several agents, git worktrees and CI runners build the same commit at the same time: each of them starts from nothing. On the real-world workspace we measured, a stock release build in a fresh worktree took **19.9 s** and `blood check` took **8.7 s**, even though the identical commit had just been built next door.

**VEIN** sits in front of the compiler. You run `vein blood <args>` instead of `blood <args>`; VEIN computes a content-addressed key from everything the compile can observe and either replays verified outputs from its store or runs the compiler once and stores the result.

- **Replay across worktrees and machines.** Keys use workspace-relative paths, so the same commit hits in any worktree. The fresh-worktree release build above drops to **22 ms** and `blood check` to **7 ms**, with byte-identical output.
- **Sound, or it steps aside.** VEIN caches only what it can trace: Blood sources, manifests, the lock file, the compiler and its standard library, the host C toolchain and the compiler's environment. When a compile could read something else (a target for another OS, native link inputs for the target OS, untraceable `BLOOD_*` paths, unknown flags, outputs outside the workspace), VEIN *bypasses*: it runs the compiler exactly as you invoked it and stores nothing. Every replay re-checks the recorded reads and re-hashes every object it replays.
- **One compile for N concurrent builders.** A per-key flight lock lets one process compile while the others wait and replay its result. Four worktrees building the same commit at once on an empty store shared one compile and finished in **50.8 s** of wall time instead of **233.6 s**; the compile itself was not faster. A cross-process admission gate leases memory from recorded RSS peaks and live host pressure to keep concurrent compiles from pushing the machine into swap.
- **Warp Remote CAS.** `vein serve` is a built-in HTTP/1.1 cache server; `file://` remotes work on a shared volume. Every downloaded object is verified against its BLAKE3 digest before use. A remote cache hit on an empty local store (loopback) replayed the release build in **258 ms**, without compiling.
- **Optional patched driver.** `scripts/sync-driver.sh` builds `vein-blood-driver`, Blood 0.0.22 with [`patches/vein-driver.patch`](patches/vein-driver.patch), which lets the resident compiler daemon serve `--release` builds and keep the query session warm across 1-line edits, lets one shared daemon serve every worktree, and adds sealed library bundles. VEIN finds it automatically and also works with stock `blood`.

---

## Measured Benchmarks

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/benchmarks-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/media/benchmarks-light.svg">
  <img alt="VEIN measured benchmark medians against stock blood" src="docs/media/benchmarks-light.svg" width="100%">
</picture>

Medians on a real-world 22k-LOC Blood 0.0.19 workspace (122 `.blood` files, 21,963 lines, 11.4 MB release binary), on a Linux 6.12 x86_64 VM with an 8-core Intel Xeon, 15 GiB RAM and Clang/LLD 19.1.7. All 178 runs exited 0, and every release binary was byte-identical across stock `blood`, `vein-blood-driver` and `vein` (SHA-256 prefixes below).

### Cache hits: what VEIN accelerates

| Scenario | n | Stock `blood` | `vein` | Result | Output SHA-256 |
| :--- | ---: | ---: | ---: | ---: | :--- |
| **Fresh worktree, release build** (local hit) | 5 | 19.898 s | **0.022 s** | **904.5× faster** | `f8c785123ce12950` (identical) |
| **Fresh worktree, `blood check`** (local hit) | 5 | 8.686 s | **0.007 s** | **1,240.9× faster** | no artifact |
| **Fresh worktree after a 1-line edit** (local hit) | 5 | 19.557 s | **0.029 s** | **674.4× faster** | `dc6a009f177eb75a` (identical) |
| **4 agents build the same commit at once, empty store** (wall; 1 compile + 3 coalesced) | 3 | 233.557 s | **50.791 s** | **4.6× faster** | `f8c785123ce12950` |
| **Warp Remote CAS: remote cache hit on an empty local store (loopback)** | 5 | 19.898 s fresh-worktree build · 47.437 s zero-cache cold build | **0.258 s** | **77.1× · 183.9× faster** | `f8c785123ce12950` (remote-hit) |
| No-op rebuild, same worktree (local hit) | 5 | 0.096 s | **0.049 s** | 2.0× faster | `f8c785123ce12950` |

The Warp Remote CAS row is a **remote cache hit on an empty local store over loopback**: VEIN compiled nothing, it downloaded the stored result, verified it and installed it. It is not a cold build. The ratios compare that hit against what stock `blood` needs for the same binary without a cache.

### Zero-cache and incremental compiles: what VEIN does not accelerate

| Scenario | n | Stock `blood` | `vein` | Result | Output SHA-256 |
| :--- | ---: | ---: | ---: | ---: | :--- |
| **True zero-cache cold build** (first miss, empty store, release) | 5 | 47.437 s | 52.101 s | **+9.8% slower** | `f8c785123ce12950` |
| 1-line edit, same worktree (incremental miss) | 5 | 8.980 s | 10.664 s | +18.8% slower | `dc6a009f177eb75a` |
| Zero-cache `blood check` (first miss) | 5 | 8.700 s | 11.516 s | +32.4% slower | no artifact |

When there is nothing to reuse, VEIN costs time: the first miss pays for hashing, staging and publishing, and part of the gap comes from `vein-blood-driver` itself, which was slower than stock `blood` on these compiles. **[docs/BENCHMARKS.md](docs/BENCHMARKS.md)** has the methodology, the driver-only column, min/max for every scenario and the raw CSV.

> [!NOTE]
> These runs predate the two bypass fixes in this release. To get past them, the benchmark removed one Windows-only `Link` line from the workspace and exported `BLOOD_TOOLCHAIN=local` for all three configurations. Without those workarounds VEIN bypassed every run (see [Honest caveats](#honest-caveats)). Neither workaround is needed any more; the benchmark has not been re-run on that workspace since.

<details>
<summary><strong>Run the built-in paired benchmark (<code>vein bench</code>)</strong></summary>

```sh
vein bench
```

`vein bench` generates a 41-file, 361-function Blood project in a temporary directory and runs VEIN and plain `blood` back to back, 6 samples per row, swapping which goes first each round. It reports warm hits, zero-cache misses into an empty store, a hit from a second worktree, remote cache hits on an empty local store (`file://` and `vein serve`), a one-file edit, a `vein watch` row and the three `VEIN_FORK` policies, then checks that every hit and miss had the expected disposition and that every hit was byte-identical. Its numbers describe that small generated project, not the table above.

</details>

---

## Quickstart

### Requirements

- [Blood 0.0.30](https://github.com/anomalyco/blood/releases/tag/v0.0.30) on a host Blood supports: Linux x86-64 (glibc 2.27+, Clang 16+), Linux arm64 (glibc 2.27+, Clang 18+ such as `clang-19`/`lld-19`), macOS on Apple Silicon with the Xcode Command Line Tools (Apple Clang 17+), or Windows x86-64 (MSVC + LLVM/LLD). Blood `0.0.30` enforces the non-Windows AArch64 Clang 18+ / Apple Clang 17+ floor. Only targets for the host OS are cacheable. Every other target (iOS, Android, WASM/WASI or another desktop OS) bypasses the cache and runs the compiler uncached.
- `git` and `bash` to build `vein-blood-driver`.

### 1. Install Blood and build `vein`

```sh
curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh
sh install.sh --version 0.0.30
export PATH="$HOME/.blood/bin:$PATH"

git clone https://github.com/207studio-oss/vein && cd vein
blood pkg fetch
blood build --release vein_cli.main -o vein
```

### 2. Build `vein-blood-driver` next to it (recommended)

```sh
VEIN_INSTALL_DIR="$HOME/.local/bin" ./scripts/sync-driver.sh
install -m 0755 vein "$HOME/.local/bin/vein"
```

The script clones the Blood tag that matches your `blood --version`, applies `patches/vein-driver.patch`, builds the driver with your stock compiler and seals its standard library into `std-store/` beside it. It compiles the whole Blood compiler. On macOS it does so twice, for ThinLTO and PGO: on an Apple M4 Mac mini under other load that took 9 minutes with a peak resident size of 5.8 GiB. Elsewhere, or with `VEIN_DRIVER_PGO=0`, it builds once (5.5 minutes and more than 8 GB of RAM on a 4-vCPU Linux VM) and the driver compiles slower than stock `blood`. `VEIN_DRIVER_PGO=1` opts in on Linux; the script looks for `llvm-profdata` beside Clang and for versioned names such as `llvm-profdata-19`. On Linux x86_64 the driver is built for `x86-64-v3`, the same ISA as the official Blood release. VEIN looks for `vein-blood-driver` beside the `vein` executable, then in `~/.local/bin`, then falls back to `blood` on `PATH` (set `VEIN_BLOOD_BIN` to choose explicitly).

### 3. Check the setup

```sh
vein doctor
```

On the Linux VM used for this README (paths shortened):

```text
host: x86_64-unknown-linux-gnu, 4 cpus
memory: 14.7GiB available of 15.6GiB, swap 0B, pressure normal
admission: 4 cpu slots, 2.0GiB headroom
compiler: ~/.local/bin/vein-blood-driver (vein-blood-driver)
daemon: worktree (vein-blood-driver default)
library bundle: not created yet at ~/.cache/vein/lib; run vein toolchain prime --deps
compiler version: blood 0.0.19 (#1546c9e7, store vintage #c0ae8ad1)
store: ~/.cache/vein (write, read, delete ok)
remote: not configured
```

### 4. Build through the cache

```sh
cd my-blood-workspace
vein blood build --release           # first run compiles and stores the result (miss)
vein blood build --release           # replays it (hit)

git worktree add ../feature && cd ../feature
vein blood check                     # replays from the same store
VEIN_LOG=1 vein blood test           # one stderr line: hit, miss or bypass, timings and the reason
```

`alias blood='vein blood'` is safe for agents: VEIN locates the real compiler itself and never calls the alias. For the edit loop, leave `vein watch -- build` running: it pre-warms each settled save, cancels a stale compile when you save again, and the next `vein blood build` hits. Full flags, environment variables and exit codes are in **[docs/CLI.md](docs/CLI.md)**.

---

## Warp Remote CAS (`vein serve`)

Share verified builds between CI runners, dev containers and new machines without extra infrastructure:

```sh
# 1. Run the server. Loopback needs no token; any other address refuses to start without one.
export VEIN_SERVE_TOKEN="$(openssl rand -hex 32)"
vein serve --bind 127.0.0.1:7878 --dir /srv/vein-cas

# 2. Seed it from CI or a warm machine (read-write)
VEIN_REMOTE_URL=http://127.0.0.1:7878 VEIN_REMOTE_WRITE=1 VEIN_REMOTE_TOKEN="$VEIN_SERVE_TOKEN" \
  vein blood build --release

# 3. A machine with an empty local store, or a fresh worktree, gets a remote cache hit (read-only by default)
VEIN_REMOTE_URL=http://127.0.0.1:7878 VEIN_REMOTE_TOKEN="$VEIN_SERVE_TOKEN" \
  vein blood build --release        # vein: remote-hit
```

- **Protocol.** `GET`/`PUT` on `/v1/probes/<hex>`, `/v1/generations/<hex>` and `/v1/blobs/<hex>`, `HEAD` on blobs, and `/v1/health`. Uploads are checked on arrival: blob bytes must hash to their name, a generation must decode, match its digest and reference only stored blobs, and a probe may list only stored generations.
- **Verification on pull.** A pulled generation must match its BLAKE3 digest, belong to the requested key, have exit code 0 and pass the same input and output checks as a local hit; every blob is re-hashed before it enters the local store.
- **Auth.** `--token` or `VEIN_SERVE_TOKEN` guards every route, including `/v1/health`. Set `VEIN_SERVE_WRITE_TOKEN` as well to give uploads a separate token; reads then accept either one. Bearer tokens are compared in constant time.
- **Transport.** `vein serve` speaks plain HTTP. Put it behind a TLS-terminating proxy and point clients at `https://`. Clients refuse a plain `http://` remote that is not on loopback unless `VEIN_REMOTE_ALLOW_INSECURE_HTTP=1`, and send a token over it only with `VEIN_REMOTE_ALLOW_INSECURE_TOKEN=1`.
- **Shared volume.** `VEIN_REMOTE_URL=file:///mnt/shared/vein-cas` uses a directory instead of a server.

Anyone who can write to a remote can make clients replay the outputs they publish, so give write tokens only to builders you trust, such as CI. See [SECURITY.md](SECURITY.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#remote-cache).

---

## Distributed compilation with `VEIN_WORKERS`

A cache miss can send LLVM IR shards to trusted machines running `vein serve`. Start a worker with Clang on its PATH and set the same token in the client shell. This example uses loopback. For other machines, use a TLS proxy and list its HTTPS URLs separated by commas.

```sh
VEIN_SERVE_TOKEN="$TOKEN" vein serve --bind 127.0.0.1:7878
```

```sh
VEIN_WORKERS=http://127.0.0.1:7878 VEIN_WORKERS_TOKEN="$TOKEN" vein blood build --release vein_cli.main -o vein
```

VEIN probes `GET /v1/worker-info` for a matching Clang version and sends eligible shards to `POST /v1/compile-shard`. Offload runs only when `BLOOD_CC` already names the compiler Blood will invoke; without `BLOOD_CC`, Blood keeps its own IR backend and the build stays byte-identical to stock `blood`. Use the write token if the server has a separate one. The client falls back to `VEIN_REMOTE_TOKEN` when the worker token is unset. Workers receive IR and supply object code, so use only trusted workers with the same toolchain. Unmatched workers, failed requests and unsupported compiler arguments fall back to local compilation. Leave `VEIN_WORKERS` unset for local compilation only.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/media/architecture-light.svg">
  <img alt="VEIN architecture: classify, key, look up, replay or compile once" src="docs/media/architecture-light.svg" width="100%">
</picture>

Each `vein blood` invocation is classified (only `build`, `check`, `test` and `lint` with known flags are cacheable), keyed with BLAKE3 over the workspace snapshot, the toolchain digest, the compiler environment and the normalized arguments, and then served from the first place that has a verified result: the local store (**hit**), another process building the same key (**coalesced**), or the remote (**remote-hit**). Otherwise VEIN takes a memory/CPU lease, compiles into private staging, checks that nothing it traced changed during the compile, and publishes the result (**miss**). Failed compiles, disturbed compiles and test runs whose verdicts Blood did not all reuse are never stored. The full walkthrough is in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

### Workspace layout

| Path | Responsibility |
| :--- | :--- |
| [`crates/vein-core`](crates/vein-core) | Pure domain model: BLAKE3 digests, cache keys (`UnitSpec`, `ProbeSpec`), generations, the binary codec, replay validation and the memory scheduler. No file, clock, network or process access. |
| [`crates/vein-sys`](crates/vein-sys) | OS layer: atomic writes, owner-only directories, file locks, processes with peak RSS, host memory and pressure. |
| [`crates/vein-runtime`](crates/vein-runtime) | The cache: CAS store, workspace and toolchain hashing, the driver pipeline, singleflight, admission leases, sessions and forking, library bundles, the remote client and the `vein serve` server. |
| [`crates/vein-cli`](crates/vein-cli) | The `vein` command: `blood`, `doctor`, `status`, `du`, `verify`, `gc`, `serve`, `toolchain prime`, `daemon`, `watch`, `bench`. |
| [`patches/vein-driver.patch`](patches/vein-driver.patch) | Changes to Blood 0.0.22 that make `vein-blood-driver`: library bundles (`--lib-bundle`) and a shared resident daemon. |
| [`scripts/sync-driver.sh`](scripts/sync-driver.sh) | Builds and installs `vein-blood-driver` and its `std-store/` for the Blood version on your `PATH`. |

---

## CLI overview

| Command | What it does |
| :--- | :--- |
| `vein blood <args...>` | Run the Blood compiler through the cache; all arguments pass through. |
| `vein doctor` | Check the host, compiler, daemon mode, library bundle, store and remote. |
| `vein status` / `vein du` | Store contents, live leases and recorded memory peaks / disk usage per category. |
| `vein verify` | Re-hash the store offline; exit 1 on damage. |
| `vein gc [--cap SIZE] [--dry-run]` | Shrink the store to a cap (default `VEIN_CAP`, else 20 GiB). |
| `vein serve [--bind ADDR] [--dir DIR] [--token TOKEN]` | Run the Warp Remote CAS server (default `127.0.0.1:7878`). |
| `vein toolchain prime [--deps]` | Hash the toolchain now so the next build does not have to; `--deps` first seals the workspace's locked packages into a library bundle. |
| `vein daemon <start\|stop\|status>` | Manage the resident compiler daemon of this worktree, or the shared one. |
| `vein watch [--poll-ms N] -- <blood args...>` | Pre-warm the store after each settled edit by running the build. A newer edit cancels a stale pre-warm. |
| `vein bench` | Measure cache behaviour on a generated project. |

Every flag, environment variable, bypass reason and exit code: **[docs/CLI.md](docs/CLI.md)**.

---

## Honest caveats

- **VEIN is not a cold-compile accelerator.** A true zero-cache cold build took 52.101 s under VEIN against 47.437 s stock (+9.8% first-miss cost); a 1-line incremental rebuild in the same worktree cost +18.8% and a zero-cache `blood check` +32.4%. VEIN pays off when results are reused: other worktrees, concurrent agents, CI runners, machines sharing a Warp Remote CAS, or repeated builds.
- **VEIN bypasses rather than guesses.** Native link inputs for the target OS (`c_sources`, `libs`, `lib_dirs`, `ld_flags`, `c_flags`, `include_dirs`, `frameworks` in `common` or the target's `Link` block), `BLOOD_*` variables that point at untraceable inputs (`BLOOD_STD_STORE`, `BLOOD_SYSROOT` and others), unknown flags, `--pgo` other than `off`, any `--target` for an OS other than the host's, `blood run` and `lint --fix` all run uncached. `VEIN_LOG=1` prints the reason.
- **Two bypass bugs were found while benchmarking and are fixed in this release.** A Windows-only `windows: Link { libs: ["ntdll"] }` block made VEIN bypass on Linux, and a workspace pinned to `toolchain: "0.0.19"` rejected `vein-blood-driver` unless `BLOOD_TOOLCHAIN=local` was exported. The unmodified workspace bypassed every run (cold 48.985 s vs 45.558 s stock). See the [CHANGELOG](CHANGELOG.md).
- **Tests are replayed only when Blood itself reused every verdict.** The first `vein blood test` after a change is a miss that is not stored; once Blood reports nothing executed, the run is stored and later runs are hits.
- **No copy-on-write.** Replays copy verified blobs into staging and install them by atomic rename.
- **The library bundle did not pay off on a single zero-cache build.** `vein toolchain prime --deps` took 76.4 s, and the zero-cache build after it took 48.9 s (vs 52.1 s for a plain VEIN zero-cache build) and produced a different binary hash. It is optional.
- **One benchmark workspace, one machine.** The numbers come from one 22k-LOC workspace on one Linux x86-64 VM that was not idle (1-minute load averages are in the raw CSV), and the Warp Remote CAS numbers are remote cache hits from a loopback server, so they include no network latency.
- **Pre-alpha upstream.** Blood is early pre-alpha and VEIN tracks it exactly: the patch and the store format target Blood 0.0.22.

---

## Verification

On Windows, use Python 3 and run the following in Git Bash from the workspace root before testing.

```sh
export VEIN_TEST_SHELL="$(cygpath -w /usr/bin/sh.exe)"
vein blood build vein_fixture.main -o vein-fixture.exe
```

```sh
blood pkg fetch
blood check
blood test
python3 docs/media/render.py --check   # SVG charts still match docs/benchmarks/*.csv
```

`blood test` runs 387 unit and integration tests, many of them against the real compiler and small fake compilers. Two of them depend on the host: one expects `/root` to be mode `0700`, and one expects a directory's timestamps to change when a file is created and removed within a few milliseconds, which coarse kernel timestamps do not guarantee. They fail on some Linux VMs for that reason; [CONTRIBUTING.md](CONTRIBUTING.md#known-host-dependent-tests) has details.

---

## Documentation & Community

| Document | Description |
| :--- | :--- |
| **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** | Store layout, cache keys, the run pipeline, replay validation, singleflight, admission, sessions, remote cache and server |
| **[docs/CLI.md](docs/CLI.md)** | Every command, flag, environment variable, bypass reason and exit code |
| **[docs/BENCHMARKS.md](docs/BENCHMARKS.md)** | Methodology, hardware, every scenario with median/min/max/n, SHA-256 verification and the raw CSV |
| **[CHANGELOG.md](CHANGELOG.md)** | Release history, starting with `v0.1.0` |
| **[CONTRIBUTING.md](CONTRIBUTING.md)** | Crate boundaries, the soundness rule, tests and the PR checklist |
| **[SECURITY.md](SECURITY.md)** | Threat model and private vulnerability reporting |
| **[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)** | Community standards (Contributor Covenant 2.1) |

## License

MIT. See [LICENSE](LICENSE).
