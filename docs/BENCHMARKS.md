# Benchmarks

This page documents the measurements behind the README for VEIN v0.1.0: what was run, on what, how often, and every number that came out, including the scenarios where VEIN is slower than stock `blood`.

VEIN v0.1.0 is a **worktree, multi-agent and Warp Remote CAS cache-hit accelerator**. The large speedups below are all cache hits: a result was replayed from the local store, shared with a concurrent build of the same commit, or fetched from a Warp Remote CAS server. VEIN is **not** a zero-cache cold-compile accelerator: the true zero-cache cold build took 47.437 s with stock `blood` and 52.101 s with VEIN, a +9.8% first-miss cost.

- Raw data: [`docs/benchmarks/results-2026-12-24.csv`](benchmarks/results-2026-12-24.csv) (178 rows, one per run).
- Charts: [`docs/media/benchmarks-dark.svg`](media/benchmarks-dark.svg) and [`docs/media/benchmarks-light.svg`](media/benchmarks-light.svg) are generated from that CSV by [`docs/media/render.py`](media/render.py); CI fails if they drift from it.

## Summary

### Cache hits: what VEIN accelerates

| Scenario | n | Stock `blood` | `vein` | Result |
| :--- | ---: | ---: | ---: | ---: |
| Fresh worktree, release build (local hit) | 5 | 19.898 s | **0.022 s** | **904.5× faster** |
| Fresh worktree, `blood check` (local hit) | 5 | 8.686 s | **0.007 s** | **1,240.9× faster** |
| Fresh worktree after a 1-line edit (local hit) | 5 | 19.557 s | **0.029 s** | **674.4× faster** |
| 4 agents build the same commit at once on an empty store (wall; 1 compile + 3 coalesced) | 3 | 233.557 s | **50.791 s** | **4.6× faster** |
| Warp Remote CAS: remote cache hit on an empty local store (loopback), vs stock fresh-worktree build | 5 | 19.898 s | **0.258 s** | **77.1× faster** |
| Warp Remote CAS: remote cache hit on an empty local store (loopback), vs stock zero-cache cold build | 5 | 47.437 s | **0.258 s** | **183.9× faster** |
| No-op rebuild, same worktree (local hit) | 5 | 0.096 s | **0.049 s** | 2.0× faster |

The 0.258 s Warp Remote CAS figure is a **remote cache hit on an empty local store over loopback**: VEIN compiled nothing; it downloaded the stored result from `vein serve`, verified it and installed it. It is not a cold build. The 4-agent row is a cache-sharing win too: one agent compiled (50.8 s, slower than a single stock build) and the other three replayed its result instead of compiling.

### Zero-cache and incremental compiles: what VEIN does not accelerate

| Scenario | n | Stock `blood` | `vein` | Result |
| :--- | ---: | ---: | ---: | ---: |
| True zero-cache cold build (first miss, empty store, release) | 5 | 47.437 s | 52.101 s | **+9.8% slower** |
| 1-line edit, same worktree (incremental miss) | 5 | 8.980 s | 10.664 s | +18.8% slower |
| Zero-cache `blood check` (first miss) | 5 | 8.700 s | 11.516 s | +32.4% slower |

All values are medians of wall-clock time. Ratios are stock median ÷ VEIN median; percentages are VEIN median ÷ stock median − 1.

## Environment

| | |
| :--- | :--- |
| Host | Linux 6.12 x86_64 VM, 8-core Intel Xeon, 15 GiB RAM |
| Stock compiler (S) | `blood 0.0.19 (#5e13f0cd, store vintage #c0ae8ad1)` |
| Patched driver (D) | `vein-blood-driver`, reporting `blood 0.0.19 (#9c2154a3)`, built by `scripts/sync-driver.sh` |
| VEIN (V) | `vein` at commit `58507488ae2797ef7657d1983bac2f193545fbf1`, using `vein-blood-driver` found automatically |
| C toolchain | Clang 19.1.7, LLD 19.1.7 |
| Workspace | A real-world Blood 0.0.19 workspace: 122 `.blood` files, 21,963 lines; its release binary is 11.4 MB |
| Date | 2026-12-24 |

The workspace is a private application and is not named here. Its source is not needed to read the results: every row records the SHA-256 prefix of the binary that was produced.

## Configurations

- **S, stock `blood`**: the command run directly with the stock 0.0.19 compiler.
- **D, `vein-blood-driver`**: the same command run directly with the patched driver, without VEIN. It isolates what the driver costs or saves on its own.
- **V, `vein`**: the same command as `vein blood <args>`, with `vein-blood-driver` as the compiler.

Rounds interleave the configurations and rotate which goes first (visible in the CSV order: V, S, D in round 1; D, V, S in round 2; S, D, V in round 3, and so on).

## Scenarios

| CSV name | What was measured |
| :--- | :--- |
| `cold` | True zero-cache cold build: the first release build of the workspace; for V, a miss into an empty store |
| `noop` | The same release build again in the same worktree, nothing changed |
| `fresh_worktree` | Release build in a new git worktree of the same commit, after the cold build |
| `edit_incremental` | Release build in the same worktree after a 1-line edit |
| `fresh_worktree_same_edit` | Release build in a new worktree carrying the same 1-line edit, after it was built once |
| `check_cold`, `check_fresh_worktree` | `blood check`, first run and then in a new worktree |
| `parallel4_job1..4`, `parallel4_wall` | Four worktrees building the same commit at the same time with nothing cached; per-job times and the wall time of the whole set. With VEIN, one job compiles and three are coalesced onto it |
| `remote_push_cold` | V zero-cache cold build with `VEIN_REMOTE_WRITE=1`, uploading to `vein serve` on loopback |
| `remote_pull_empty_store` | Remote cache hit on an empty local store: a V build with nothing in its local store, served by that loopback server without compiling |
| `prime_deps`, `cold_after_prime` | `vein toolchain prime --deps`, then a cold V build that uses the sealed library bundle |
| `asis_cold`, `asis_fresh_worktree` | The unmodified workspace, before the bypass fixes (see below) |

The CSV columns are `scenario, config, round, seconds, exit, disposition, load1, sha256`: `disposition` is the outcome VEIN logged with `VEIN_LOG=1`, `load1` is the 1-minute load average when the run started, and `sha256` is the first 16 hex digits of the SHA-256 of the produced release binary (`-` when the command produces none).

## Workarounds and the bypass bugs

The unmodified workspace (`asis_*`, n = 3) made VEIN bypass every run, for two reasons that this release fixes:

1. One package manifest declares `windows: Link { libs: ["ntdll"] }`. VEIN treated any native link field as untraced, even in a block Blood only reads when targeting Windows.
2. The workspace pins `toolchain: "0.0.19"`. VEIN took a compiler's version from its parent directory name (`toolchains/v0.0.19/blood`), so `vein-blood-driver`, installed beside `vein`, never matched the pin unless `BLOOD_TOOLCHAIN=local` was exported.

| Scenario | n | Stock `blood` | `vein` (bypass) | `vein` vs stock |
| :--- | ---: | ---: | ---: | ---: |
| Unmodified workspace, cold | 3 | 45.558 s | 48.985 s | +7.5% |
| Unmodified workspace, fresh worktree | 3 | 18.957 s | 22.296 s | +17.6% |

For every other scenario, the benchmark removed that one Windows-only `Link` line from the workspace and exported `BLOOD_TOOLCHAIN=local` for S, D and V alike. With the fixes in this release neither workaround is needed; VEIN now reads the version from the compiler's own `--version` banner and ignores `Link` blocks for other target OSes. The workspace has not been re-measured with the fixes, so no numbers are claimed for it.

## Every scenario

Medians, minimums and maximums in seconds. "VEIN dispositions" counts what VEIN logged across the runs.

| Scenario | Config | n | Median (s) | Min (s) | Max (s) | VEIN dispositions | Output SHA-256 (first 16 hex) |
| :--- | :---: | ---: | ---: | ---: | ---: | :--- | :--- |
| `cold` | S | 5 | 47.437 | 46.889 | 47.773 | — | `f8c785123ce12950` |
| `cold` | D | 5 | 50.417 | 48.394 | 52.216 | — | `f8c785123ce12950` |
| `cold` | V | 5 | 52.101 | 51.539 | 55.681 | miss ×5 | `f8c785123ce12950` |
| `noop` | S | 5 | 0.096 | 0.092 | 0.106 | — | `f8c785123ce12950` |
| `noop` | D | 5 | 0.116 | 0.109 | 0.122 | — | `f8c785123ce12950` |
| `noop` | V | 5 | 0.049 | 0.041 | 0.057 | hit ×5 | `f8c785123ce12950` |
| `fresh_worktree` | S | 5 | 19.898 | 19.088 | 20.675 | — | `f8c785123ce12950` |
| `fresh_worktree` | D | 5 | 23.366 | 22.535 | 24.903 | — | `f8c785123ce12950` |
| `fresh_worktree` | V | 5 | 0.022 | 0.022 | 0.027 | hit ×5 | `f8c785123ce12950` |
| `edit_incremental` | S | 5 | 8.980 | 8.766 | 9.300 | — | `dc6a009f177eb75a` |
| `edit_incremental` | D | 5 | 9.549 | 9.215 | 10.029 | — | `dc6a009f177eb75a` |
| `edit_incremental` | V | 5 | 10.664 | 10.409 | 10.948 | miss forked ×5 | `dc6a009f177eb75a` |
| `fresh_worktree_same_edit` | S | 5 | 19.557 | 19.411 | 20.325 | — | `dc6a009f177eb75a` |
| `fresh_worktree_same_edit` | D | 5 | 23.299 | 22.505 | 25.046 | — | `dc6a009f177eb75a` |
| `fresh_worktree_same_edit` | V | 5 | 0.029 | 0.027 | 0.037 | hit ×5 | `dc6a009f177eb75a` |
| `check_cold` | S | 5 | 8.700 | 8.422 | 9.496 | — | — |
| `check_cold` | D | 5 | 10.694 | 10.597 | 11.938 | — | — |
| `check_cold` | V | 5 | 11.516 | 11.103 | 11.689 | miss ×5 | — |
| `check_fresh_worktree` | S | 5 | 8.686 | 8.511 | 9.193 | — | — |
| `check_fresh_worktree` | D | 5 | 10.820 | 10.469 | 11.097 | — | — |
| `check_fresh_worktree` | V | 5 | 0.007 | 0.007 | 0.010 | hit ×5 | — |
| `parallel4_wall` | S | 3 | 233.557 | 224.685 | 238.347 | — | — |
| `parallel4_wall` | D | 3 | 246.869 | 243.357 | 755.088 | — | — |
| `parallel4_wall` | V | 3 | 50.791 | 50.559 | 53.573 | — | — |
| `parallel4_job1` | S | 3 | 223.654 | 149.042 | 224.666 | — | `f8c785123ce12950` |
| `parallel4_job1` | D | 3 | 243.337 | 158.020 | 625.791 | — | `f8c785123ce12950` |
| `parallel4_job1` | V | 3 | 50.762 | 50.519 | 53.541 | coalesced ×3 | `f8c785123ce12950` |
| `parallel4_job2` | S | 3 | 233.537 | 220.312 | 238.327 | — | `f8c785123ce12950` |
| `parallel4_job2` | D | 3 | 246.849 | 238.148 | 755.064 | — | `f8c785123ce12950` |
| `parallel4_job2` | V | 3 | 50.771 | 50.540 | 53.515 | coalesced ×2, miss ×1 | `f8c785123ce12950` |
| `parallel4_job3` | S | 3 | 226.721 | 222.780 | 238.041 | — | `f8c785123ce12950` |
| `parallel4_job3` | D | 3 | 239.741 | 239.132 | 754.726 | — | `f8c785123ce12950` |
| `parallel4_job3` | V | 3 | 50.731 | 50.522 | 53.545 | coalesced ×2, miss ×1 | `f8c785123ce12950` |
| `parallel4_job4` | S | 3 | 232.390 | 221.864 | 237.093 | — | `f8c785123ce12950` |
| `parallel4_job4` | D | 3 | 244.618 | 243.247 | 754.711 | — | `f8c785123ce12950` |
| `parallel4_job4` | V | 3 | 50.764 | 50.473 | 53.552 | coalesced ×2, miss ×1 | `f8c785123ce12950` |
| `remote_push_cold` | V | 5 | 53.872 | 52.788 | 54.565 | miss ×5 | `f8c785123ce12950` |
| `remote_pull_empty_store` | V | 5 | 0.258 | 0.251 | 0.307 | remote-hit ×5 | `f8c785123ce12950` |
| `prime_deps` | V | 3 | 76.431 | 75.737 | 77.278 | — | — |
| `cold_after_prime` | V | 3 | 48.920 | 48.629 | 50.204 | miss ×3 | `a27e2b572ccb01c8` |
| `asis_cold` | S | 3 | 45.558 | 45.037 | 46.053 | — | `f8c785123ce12950` |
| `asis_cold` | V | 3 | 48.985 | 47.761 | 49.546 | bypass ×3 | `f8c785123ce12950` |
| `asis_fresh_worktree` | S | 3 | 18.957 | 18.630 | 19.621 | — | `f8c785123ce12950` |
| `asis_fresh_worktree` | V | 3 | 22.296 | 22.228 | 22.698 | bypass ×3 | `f8c785123ce12950` |

## Output verification

- Every one of the 178 runs exited 0.
- Every release build from the same source state produced the same binary in S, D and V: `f8c785123ce12950` for the unedited workspace (including the 12 parallel jobs, the remote push and the remote cache hits) and `dc6a009f177eb75a` after the 1-line edit. Hits, coalesced runs and remote hits replayed exactly the bytes a compile produced.
- The build after `vein toolchain prime --deps` produced a different binary, `a27e2b572ccb01c8`, identical across its 3 runs. It links against the sealed library bundle, so it is not expected to match the non-bundle build byte for byte.

## Where the time goes

The driver on its own was slower than stock `blood` on every non-trivial build in this workspace, so part of VEIN's first-miss gap belongs to the driver:

| Scenario | D vs S | V vs D | V vs S |
| :--- | ---: | ---: | ---: |
| Cold release build | +6.3% | +3.3% | +9.8% |
| 1-line edit, same worktree | +6.3% | +11.7% | +18.8% |
| Cold `blood check` | +22.9% | +7.7% | +32.4% |
| Fresh worktree, release build | +17.4% | 1,062.1× faster | 904.5× faster |
| 4 agents on the same commit (wall) | +5.7% | 4.9× faster | 4.6× faster |

- **Misses.** On a miss VEIN hashes the workspace and toolchain, takes an admission lease, compiles into private staging, re-checks its inputs after the compile and publishes the outputs. On a cold store the toolchain hashing overlaps with the compile.
- **Incremental edits.** The `edit_incremental` misses were logged as `miss forked`, meaning VEIN restored a stored compiler session into the worktree before compiling (see [ARCHITECTURE.md](ARCHITECTURE.md#sessions-and-forking)). VEIN's own share of that miss was 11.7% over the driver alone; the data does not split it further.
- **Remote.** Uploading added 3.4% to a cold build (`remote_push_cold` 53.872 s vs `cold` 52.101 s). The remote cache hit on an empty local store (loopback) took 0.258 s, about 0.24 s more than a local fresh-worktree hit.
- **Library bundle.** `vein toolchain prime --deps` took 76.431 s; the cold build after it took 48.920 s, 6.1% less than a plain VEIN cold build but still 3.1% more than stock. Over one cold build the bundle does not pay for itself.
- **Parallel.** With VEIN one job compiled and the other three were coalesced onto it, so all four finished within 0.1 s of each other. Round 2 of the driver-only run took 755.088 s of wall time against 243.357 s and 246.869 s for the other rounds; the cause was not investigated, and the median is reported.

## Limits of this data

- One workspace, one machine, one day. Other workspaces, file systems and CPUs will differ.
- The VM was not idle: 1-minute load averages ranged from 2.46 to 10.73 across runs (recorded per row).
- n is 5 for most scenarios and 3 for the parallel, bundle and unmodified-workspace scenarios.
- The remote server ran on loopback, so the remote cache hit numbers do not include network latency or bandwidth.
- The harness that drove these runs lived beside the private workspace and is not part of this repository. The CSV is published as recorded.

## Reproducing on your own workspace

```sh
VEIN_LOG=1 vein blood build --release            # cold: miss
VEIN_LOG=1 vein blood build --release            # no-op: hit
git worktree add ../wt && cd ../wt
VEIN_LOG=1 vein blood build --release            # fresh worktree: hit
sha256sum <binary> ../<repo>/<binary>            # byte-identical
```

For a self-contained run, `vein bench` builds a generated 41-file project, alternates VEIN and plain `blood` for 6 samples per row and verifies dispositions and byte-identical hits (see [docs/CLI.md](CLI.md#vein-bench)). Its numbers describe that small project, not the table above.

When you publish numbers, include the commands, the toolchain versions, the OS and file system, the hardware and the raw per-run data, as this page does.
