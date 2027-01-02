# VEIN 2495abc3 vs stock Blood 0.0.30, Linux x86-64

Measured on 2027-01-02 between 12:31:11 and 12:49:13 UTC. VEIN commit `2495abc39dd0c8b0d7042817324e4b27a729693d`, stock `blood` 0.0.30. 100 measured commands, all exited 0. Every VEIN build output (42 of them) is byte-identical (SHA-256) to the stock output for the same source.

Raw data: [`2495abc3-linux.csv`](2495abc3-linux.csv) (one row per command). Summary tables below are generated from it by [`2495abc3-linux-analyze.py`](2495abc3-linux-analyze.py); its full output is [`2495abc3-linux-analysis.txt`](2495abc3-linux-analysis.txt). The harness that ran everything is [`2495abc3-linux-harness.py`](2495abc3-linux-harness.py) (`full` mode).

## Environment

| | |
| :--- | :--- |
| Machine | Grok Build cloud VM, KVM guest |
| OS | Ubuntu 24.04.5 LTS, Linux 6.12.120+ x86_64, glibc 2.39 |
| CPU | `Intel(R) Xeon(R) Processor` (family 6, model 207, stepping 2; the guest does not expose a marketing name), 4 vCPUs: 1 socket, 4 cores, 1 thread per core. Guest reports L2 8 MiB total, L3 320 MiB |
| RAM | 15.6 GiB (`MemTotal` 16,387,336 kB), no swap. A virtio memory balloon held 10 GiB at boot; it was deflated to 0 before the runs (see [Noise](#noise-and-load)) and stayed at 0 for all 100 runs |
| Disk | virtio block device, 256 GB, ext4 (`relatime`), non-rotational, 246 GB free |
| Stock compiler | `blood 0.0.30 (#b47e811c, store vintage #0a10e4f8)`, official linux-x86_64 release, tag `v0.0.30` = `c28f0905`. Installed as the README says: `curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh && sh install.sh --version 0.0.30` (install.sh SHA-256 `cdd82535…`, archive SHA-256 `634709a5df3dcea0b6922ad6d48c426cfe92987f1457c4a13e678ab4915cf1ab`, `blood` binary SHA-256 `40aa10632fa7fbcbbbd40fef9c830db6f9e4e7b67546ec5d76a7f82db5a077d4`) |
| C toolchain | Ubuntu clang 18.1.3 (`/usr/bin/clang-18`). Blood links with `/usr/bin/ld`, GNU ld (Binutils) 2.42. LLD is not installed (checked by tracing `execve` on a small build) |
| VEIN | `vein 0.2.1` built from 2495abc3 as the README says: `blood pkg fetch && blood build --release vein_cli.main -o vein` (20.1 s). Binary SHA-256 `a66334bca3cc01de4c5d16a1aa1e1a035547827b9f682852a461d8aa47162e1b`, installed at `/opt/vein-bench/bin/vein` |
| VEIN's compiler | Stock `blood` 0.0.30 (the same binary as the stock runs). `vein doctor`: `compiler: …/toolchains/v0.0.30/blood (no vein-blood-driver was found …)`, `daemon: off (stock blood default)`, `library bundle: unused, stock blood does not take one` |
| `vein-blood-driver` | Not built: `patches/vein-driver.patch` targets Blood 0.0.22 and does not apply to `v0.0.30` (see [Failed or skipped](#failed-skipped-or-not-comparable)) |
| Other | git 2.43.0, Python 3.12.3 (harness), GNU time 1.9 |

## Target workload

VEIN's own workspace at 2495abc3, the same target the other OS runs use: 5 crates, 110 `.blood` files with 25,661 lines (63 non-test files, 14,681 lines), plus the 5 locked packages from Blood `v0.0.30` (`html`, `http`, `schedule`, `tls`, `tls.io`). `docs/BENCHMARKS.md` describes a private workspace that is not available, so it was not used.

- Build: `blood build --release vein_cli.main -o vein`, producing a 3,295,648-byte executable.
- Check: `blood check`.
- 1-line edit: in `crates/vein-cli/src/cli.blood` line 147, the string `"usage: vein daemon <start|stop|status> (see vein --help)"` becomes `"usage: vein daemon start|stop|status (see vein --help)"`. It changes the output binary.

The VEIN binary under test is itself this build's output: its SHA-256 equals the stock output hash below.

## Setup

1. Installed Blood 0.0.30 with `install.sh` (above).
2. `blood pkg fetch` in the checkout (5 verified dependencies), then `blood build --release vein_cli.main -o vein`.
3. Ran the test suite once with CI's wrapper, `python3 .github/scripts/blood_test.py` (it runs `blood test --json` with longer timeouts for six slow tests): **399 picked, 399 executed, 398 passed, 1 failed, 0 refused** (48.4 s). The failure is `vein_sys private directory refuses a directory owned by someone else` (`493 != 448`: `/root` is mode 0755 on this image, the test expects 0700). `CONTRIBUTING.md` lists it as a known host-dependent test and the wrapper exits 0.
4. Tried `scripts/sync-driver.sh`'s patch step against Blood `v0.0.30`: `git apply` fails (see below). VEIN therefore runs stock `blood`, its documented fallback.
5. Deflated the memory balloon (allocated and freed 11 GiB in 256 MiB steps).

## Method

**Commands.** Every command ran from the worktree root:

```sh
# stock
~/.blood/bin/blood build --release vein_cli.main -o vein
~/.blood/bin/blood check
# VEIN
/opt/vein-bench/bin/vein blood build --release vein_cli.main -o vein
/opt/vein-bench/bin/vein blood check
# scenario 7 server and clients
vein serve --bind 127.0.0.1:7878 --dir <new empty directory>      # no token: loopback
VEIN_REMOTE_URL=http://127.0.0.1:7878 VEIN_REMOTE_WRITE=1 vein blood build --release vein_cli.main -o vein   # seed
VEIN_REMOTE_URL=http://127.0.0.1:7878 vein blood build --release vein_cli.main -o vein                      # pull
```

**Environment of each command.** All inherited `BLOOD_*` and `VEIN_*` variables removed; `PATH` with `~/.blood/bin` first; `VEIN_LOG=1` for both configurations (Blood ignores it); inherited `TERM=dumb`, `NO_COLOR=1`, `LANG=LC_ALL=en_US.UTF-8`. `BLOOD_JOBS` was not set: stock Blood picks its own job count, and per its docs and code VEIN sets `BLOOD_JOBS` to CPU slots ÷ active compile leases (4 ÷ 1 here; only one VEIN compile ran at any time, including scenario 6). Median CPU÷wall on first builds was 3.52 for stock and 3.51 for VEIN.

**Fresh state.** Each configuration's flow in each round starts with: no `blood` or `vein` process running; delete everything under `~/.cache/blood` except `v1/pkgs` (fetched package sources), which removes Blood's shared object cache `objs/`, `toolchain/`, `plan.key` and all per-checkout compiler stores `v1/ws/…`; delete the whole VEIN store `~/.cache/vein`; `sync`. Worktrees are created with `git worktree add --detach <path> 2495abc3` and never reused. Not reset: the OS page cache (not dropped), `v1/pkgs`, and the lock directories `/tmp/blood-jobserver-1000`, `/tmp/blood-publish-1000`, `/tmp/vein-1000` (only empty lock files; verified 0 bytes each).

**Scenarios.** Per round and configuration, in this order:

| # | CSV name | What ran |
| :--- | :--- | :--- |
| 1 | `first_build` | First build (완전 첫 빌드): after the fresh-state reset, in new worktree A. VEIN: miss into an empty store |
| 3 | `noop_rebuild` | Same command again in A, nothing changed |
| 2 | `edit_1line` | Apply the 1-line edit in A, same command |
| 4 | `fresh_wt_build` | New worktree B of the same commit (unedited), release build. VEIN's store holds A's result from step 1. Stock `blood` has its own shared object cache (`~/.cache/blood/objs`) from A's two builds, and an empty compiler store for B |
| aux | `check_populate` | `check` in B. For VEIN a miss that stores the check result; not a headline row |
| 5 | `fresh_wt_check` | New worktree C, `check` |
| 6 | `parallel4_job1..4`, `parallel4_wall` | Separate fresh-state reset, 4 new worktrees, 4 builds started together through a thread barrier. Wall = last finish − first start |
| 7 | `remote_push_first_build`, `remote_pull` | New `vein serve` with an empty directory; fresh-state reset; new worktree; seed build (a first build that also uploads; with a remote configured VEIN uploads before it returns, so the upload is inside the measured time). Then a second fresh-state reset (empty local VEIN store, empty Blood cache) and a new worktree; pull build. Server stopped after each round |

**Order.** Rounds 1, 3, 5 ran the stock flow first; rounds 2 and 4 ran VEIN first. Parallel rounds alternate the same way. n = 5 for scenarios 1–5 and 7, n = 3 for scenario 6.

**Timing.** Wall clock with Python `time.perf_counter()` around `subprocess.run`, so process spawn is included (spawn floor: `/bin/true` 0.5 ms, `vein --version` 0.7 ms, `blood --version` 1.4 ms, medians of 20). A 5 s idle pause precedes every measured command, and CPU busy % over that pause is recorded. After every command, stock or VEIN, the harness waits until no `blood` process and no detached `vein __publish`/`__snapshot`/`__prewarm` child remains; the longest wait was 8 ms (about one polling cycle), so no background work overlapped the next measurement. Each row also records load1, CPU steal %, `MemAvailable`, balloon size and the VEIN log line.

**Output check.** SHA-256 of `vein` after every build. The stock reference hashes are taken from the stock runs themselves.

## Results

Medians in seconds, with min–max. "Stock ÷ VEIN" is stock median ÷ VEIN median. "VEIN vs stock" is VEIN median ÷ stock median − 1.

| # | Scenario | n | Stock, median (min–max) | VEIN, median (min–max) | Stock ÷ VEIN | VEIN vs stock | VEIN disposition | VEIN output byte-identical to stock |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | First build (no cache, no compiler DB, fresh worktree) | 5 | 19.857 (19.527–20.242) | 19.990 (19.824–20.654) | 0.99 | +0.7% | miss ×5 | yes, 5/5 |
| 2 | Same worktree, 1-line edit rebuild | 5 | 3.341 (3.158–3.423) | 3.318 (3.251–3.376) | 1.01 | −0.7% | miss ×5 | yes, 5/5 |
| 3 | Same worktree, no-change rebuild | 5 | 0.058 (0.057–0.059) | 0.017 (0.016–0.017) | 3.41 | −70.7% | hit ×5 | yes, 5/5 |
| 4 | Fresh worktree release build; VEIN store populated from another worktree of the same commit | 5 | 5.232 (4.951–5.307) | 0.010 (0.010–0.013) | 523 | −99.8% | hit ×5 | yes, 5/5 |
| 5 | Fresh worktree `blood check`; VEIN store populated from another worktree | 5 | 4.237 (4.049–4.340) | 0.006 (0.006–0.006) | 706 | −99.9% | hit ×5 | no artifact |
| 6 | 4 fresh worktrees of the same commit building at once, wall time | 3 | 72.146 (71.929–72.423) | 20.011 (19.901–20.080) | 3.61 | −72.3% | miss ×3, coalesced ×9 (12 jobs; 1 miss per round) | yes, 12/12 jobs |
| 7 | Remote cache pull over loopback, empty local store; compared with the stock first builds of scenario 1 | 5 | 19.857 (19.527–20.242) | 0.277 (0.273–0.291) | 71.7 | −98.6% | remote-hit ×5 | yes, 5/5 |
| 7 | Same pull, compared with the stock fresh-worktree builds of scenario 4 | 5 | 5.232 (4.951–5.307) | 0.277 (0.273–0.291) | 18.9 | −94.7% | remote-hit ×5 | yes, 5/5 |

Scenario 7 has no stock run of its own. Its pull starts from the same local state as scenario 1 (no Blood cache, no VEIN store, fresh worktree), so it is compared with the scenario 1 stock runs; the scenario 4 comparison is given as well.

### Paired by round

Each round ran stock and VEIN back to back, so per-round differences remove some drift between rounds.

| Scenario | Rounds | Per-round VEIN vs stock, median | Min | Max | Rounds where VEIN was faster |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `first_build` | 5 | +1.5% | +0.6% | +2.0% | 0/5 |
| `edit_1line` | 5 | +0.3% | −5.0% | +4.6% | 2/5 |
| `noop_rebuild` | 5 | −71.2% | −72.9% | −70.2% | 5/5 |
| `fresh_wt_build` | 5 | −99.8% | −99.8% | −99.7% | 5/5 |
| `check_populate` | 5 | −1.4% | −2.7% | +2.6% | 4/5 |
| `fresh_wt_check` | 5 | −99.9% | −99.9% | −99.9% | 5/5 |
| `parallel4_wall` | 3 | −72.4% | −72.4% | −72.1% | 3/3 |

### Auxiliary rows

| Scenario | Config | n | Median (min–max) | Disposition | Byte-identical |
| :--- | :--- | ---: | ---: | :--- | :--- |
| `check_populate` (`check` in worktree B after its build) | stock | 5 | 4.273 (4.246–4.316) | — | no artifact |
| `check_populate` | VEIN | 5 | 4.214 (4.198–4.379) | miss ×5 | no artifact |
| `remote_push_first_build` (first build plus upload to loopback `vein serve`) | VEIN | 5 | 20.138 (20.097–20.428) | miss ×5 | yes, 5/5 |

`remote_push_first_build` median is 1.4% above the scenario 1 stock median. After each seed build the server directory held 9 files, 3,305,046 bytes.

### Every scenario and configuration

| Scenario | Config | n | Median | Min | Max | VEIN dispositions | SHA-256 (first 16 hex) |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| `first_build` | stock | 5 | 19.857 | 19.527 | 20.242 | — | `a66334bca3cc01de` |
| `first_build` | VEIN | 5 | 19.990 | 19.824 | 20.654 | miss ×5 | `a66334bca3cc01de` |
| `noop_rebuild` | stock | 5 | 0.058 | 0.057 | 0.059 | — | `a66334bca3cc01de` |
| `noop_rebuild` | VEIN | 5 | 0.017 | 0.016 | 0.017 | hit ×5 | `a66334bca3cc01de` |
| `edit_1line` | stock | 5 | 3.341 | 3.158 | 3.423 | — | `615380075bb69e07` |
| `edit_1line` | VEIN | 5 | 3.318 | 3.251 | 3.376 | miss ×5 | `615380075bb69e07` |
| `fresh_wt_build` | stock | 5 | 5.232 | 4.951 | 5.307 | — | `a66334bca3cc01de` |
| `fresh_wt_build` | VEIN | 5 | 0.010 | 0.010 | 0.013 | hit ×5 | `a66334bca3cc01de` |
| `check_populate` | stock | 5 | 4.273 | 4.246 | 4.316 | — | — |
| `check_populate` | VEIN | 5 | 4.214 | 4.198 | 4.379 | miss ×5 | — |
| `fresh_wt_check` | stock | 5 | 4.237 | 4.049 | 4.340 | — | — |
| `fresh_wt_check` | VEIN | 5 | 0.006 | 0.006 | 0.006 | hit ×5 | — |
| `parallel4_job1` | stock | 3 | 55.643 | 40.152 | 71.929 | — | `a66334bca3cc01de` |
| `parallel4_job1` | VEIN | 3 | 19.967 | 19.890 | 20.080 | coalesced ×2, miss ×1 | `a66334bca3cc01de` |
| `parallel4_job2` | stock | 3 | 56.011 | 55.907 | 71.896 | — | `a66334bca3cc01de` |
| `parallel4_job2` | VEIN | 3 | 19.995 | 19.885 | 20.080 | coalesced ×3 | `a66334bca3cc01de` |
| `parallel4_job3` | stock | 3 | 39.197 | 39.043 | 66.573 | — | `a66334bca3cc01de` |
| `parallel4_job3` | VEIN | 3 | 20.011 | 19.876 | 20.050 | coalesced ×1, miss ×2 | `a66334bca3cc01de` |
| `parallel4_job4` | stock | 3 | 72.146 | 66.012 | 72.423 | — | `a66334bca3cc01de` |
| `parallel4_job4` | VEIN | 3 | 19.987 | 19.901 | 20.074 | coalesced ×3 | `a66334bca3cc01de` |
| `parallel4_wall` | stock | 3 | 72.146 | 71.929 | 72.423 | — | `a66334bca3cc01de` |
| `parallel4_wall` | VEIN | 3 | 20.011 | 19.901 | 20.080 | 1 miss + 3 coalesced each round | `a66334bca3cc01de` |
| `remote_push_first_build` | VEIN | 5 | 20.138 | 20.097 | 20.428 | miss ×5 | `a66334bca3cc01de` |
| `remote_pull` | VEIN | 5 | 0.277 | 0.273 | 0.291 | remote-hit ×5 | `a66334bca3cc01de` |

### CPU time

Median user+sys CPU of the measured process tree (from `getrusage(RUSAGE_CHILDREN)`; excludes the `vein serve` process and detached children).

| Scenario | Stock CPU s | Stock CPU÷wall | VEIN CPU s | VEIN CPU÷wall |
| :--- | ---: | ---: | ---: | ---: |
| `first_build` | 69.71 | 3.52 | 70.17 | 3.51 |
| `noop_rebuild` | 0.06 | 1.02 | 0.01 | 0.62 |
| `edit_1line` | 4.17 | 1.24 | 4.15 | 1.24 |
| `fresh_wt_build` | 11.49 | 2.20 | 0.01 | 1.00 |
| `check_populate` | 11.15 | 2.61 | 11.05 | 2.62 |
| `fresh_wt_check` | 11.08 | 2.62 | 0.01 | 1.67 |
| `parallel4_wall` (all 4 jobs) | 286.54 | 3.97 | 70.21 | 3.51 |
| `remote_push_first_build` | — | — | 70.35 | 3.48 |
| `remote_pull` | — | — | 0.28 | 0.99 |

### VEIN's own timing (`VEIN_LOG=1`, medians in ms)

| Scenario | total | toolchain | inputs | compile | publish | overlap |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `first_build` (miss) | 19,987 | 1 | 2 | 19,955 | 7 | 256 |
| `noop_rebuild` (hit) | 15 | 2 | 11 | 0 | 0 | 0 |
| `edit_1line` (miss) | 3,316 | 2 | 1 | 3,289 | 5 | 0 |
| `fresh_wt_build` (hit) | 8 | 2 | 6 | 0 | 0 | 0 |
| `check_populate` (miss) | 4,213 | 2 | 0 | 4,189 | 3 | 0 |
| `fresh_wt_check` (hit) | 4 | 2 | 2 | 0 | 0 | 0 |
| `remote_push_first_build` (miss + upload) | 20,135 | 243 | 2 | 19,846 | 24 | 0 |
| `remote_pull` (remote-hit) | 274 | 244 | 2 | 0 | 0 | 0 |

`admit`, `hydrate` and `snapshot` were 0 ms in every run. On the first build, VEIN hashed the toolchain beside the compile (`overlap`, 256 ms). With a remote configured it hashed it before (`toolchain`, median 243 ms on the seed and 244 ms on the pull), which is most of the 0.277 s pull.

## Byte identity

- Stock: 32 builds, one hash per source state. The 27 builds of the unedited commit (5 first, 5 no-change, 5 fresh-worktree, 12 parallel jobs) all produced `a66334bca3cc01de4c5d16a1aa1e1a035547827b9f682852a461d8aa47162e1b`; the 5 edited builds all produced `615380075bb69e07a4b5469379b910ffceb665b66c52467a7fa5f0e1ba48a5db`. Stock output does not depend on the worktree path.
- VEIN: all 42 VEIN builds match the stock hash for the same source: 37 unedited (5 first-build misses, 5 no-change hits, 5 fresh-worktree hits, 12 parallel jobs with 3 misses and 9 coalesced, 5 remote-seed misses, 5 remote-hits) and 5 edited misses.
- `check` produces no artifact; all 20 `check` runs exited 0.

## Failed, skipped or not comparable

- **`vein-blood-driver` could not be built.** The README's step 2 ("recommended") runs `scripts/sync-driver.sh`, which applies `patches/vein-driver.patch` to the Blood tag matching `blood --version`. Against `v0.0.30`, `git apply --check` fails: of the 31 files the patch touches, 5 do not exist (`compiler/drive/daemon/{client,daemon_tests,server,state,wire}.blood`) and 19 others do not apply. The CHANGELOG says the patch applies to Blood 0.0.22. All VEIN numbers here are VEIN running stock `blood` 0.0.30. The stock 0.0.30 binary contains no daemon code (no `daemon` string in it), so the `BLOOD_DAEMON=0` that VEIN passes to it changes nothing.
- **Not comparable with the README tables.** Those were measured on Blood 0.0.19 with `vein-blood-driver` and a different, private 22k-line workspace.
- **Test suite.** 1 of 399 tests failed, the documented host-dependent `/root` mode test.
- **No scenario was skipped.** Remote cache support (`vein serve`, `VEIN_REMOTE_URL`) is present and documented at this commit.
- **Documentation mismatches noticed (not acted on).** `docs/CLI.md` says VEIN points `BLOOD_OBJ_CACHE` at `$VEIN_HOME/objs` unless `VEIN_OBJ_CACHE=0`; the code at this commit (`obj_cache_enabled` in `crates/vein-runtime/src/invocation.blood`) only does so when `VEIN_OBJ_CACHE` is `1`/`on`/`true`. With it unset, as here, both configurations used Blood's default `~/.cache/blood/objs`. The README says `blood test` runs 387 tests; 399 ran.
- **Runs outside the dataset.** Before the full run: the VEIN build (20.1 s), the test suite, a pilot of the harness (24 commands, one round of every scenario, 3 s pauses, no pre-run busy column; all exit 0, every output byte-identical, numbers in line with the full run; raw in [`2495abc3-linux-pilot.csv`](2495abc3-linux-pilot.csv)), one VEIN first build used to check that the harness sees the detached `vein __publish` child (22.4 s, miss), and a tiny one-file build traced with `strace` to identify the linker. None of these are in the medians. The full run was done once; no runs were dropped or repeated.

## Noise and load

- **CPU steal:** at most 0.69% of CPU time during any run.
- **Idle before each run:** CPU busy over the 5 s pause was at most 0.8%.
- **load1 at start:** 1.20–2.15 for scenarios 1–5. The parallel and remote sections ran after the stock parallel rounds (about 287 CPU-seconds each) and started at load1 2.56–5.34; load1 is a 1-minute average, and CPU busy during the 5 s pause before those runs was at most 0.3%.
- **Memory:** balloon 0 MiB inflated at every run start; `MemAvailable` 14,681–15,220 MiB; no swap configured. Before deflation, `MemAvailable` was about 5 GB and `vein doctor` reported 4.8 GiB available. VEIN's admission reads live available memory, and `blood build -h` says Blood's default job count depends on RAM, so without the deflation step either could have behaved differently.
- **Run-to-run spread, (max − min) ÷ median:** first build stock 3.6%, VEIN 4.2%; 1-line edit stock 7.9%, VEIN 3.8%; fresh-worktree build stock 6.8%.
- **Small differences.** The first-build gap (+0.7% by medians, +1.5% median of per-round pairs) is smaller than the spread but went the same way in all 5 rounds. Per round, VEIN's time outside its `compile` phase was 25–36 ms, and its `compile` phase (the same stock compiler, with VEIN's toolchain hashing running beside it) was 0.09–0.37 s longer than the paired stock build. This run does not isolate the cause further. The 1-line edit shows no consistent difference (VEIN faster in 2 of 5 rounds, −5.0% to +4.6%).
- **Parallel stock jobs** finished at very different times (39.0–72.4 s), while the wall time was stable (71.9–72.4 s). The four `blood` processes share Blood's per-user jobserver (`/tmp/blood-jobserver-1000`, 12 slot files on this host); the spread was not investigated further. Total CPU was 286.5 s, about four single builds.
- **Millisecond rows.** Scenarios 3–5 VEIN times are 6–17 ms and include process spawn (about 0.5–0.7 ms). At that scale 1 ms changes a ratio by roughly 10% (for example 5.232 ÷ 0.011 = 476 instead of 523).
- **Thermal:** not observable; the guest exposes no thermal zones or cpufreq.

## Limits

- One VM, one workload, one day, 4 vCPUs. The other OS runs are separate machines.
- OS page cache was warm in every run. "First build" means no Blood or VEIN cache and no compiler DB, with fetched package sources (`~/.cache/blood/v1/pkgs`) kept.
- The remote server ran on loopback on the same 4 vCPUs: no network latency or bandwidth limit.
- n = 5 (3 for scenario 6) gives medians and ranges, not confidence intervals.
