# VEIN 2495abc3 vs stock Blood 0.0.30, Windows x86-64

Measured on 2027-01-02, timed runs from 05:57:15 to 06:21:54 (UTC-8). VEIN commit `2495abc39dd0c8b0d7042817324e4b27a729693d`, stock `blood` 0.0.30. 110 CSV rows (104 timed commands plus 6 parallel wall-time rows); every command exited 0. All 47 VEIN build outputs are byte-identical (SHA-256) to the stock output for the same source.

Raw data: [`2495abc3-windows.csv`](2495abc3-windows.csv), one row per timed command (plus one `parallel4_wall` row per parallel round and configuration). Every table below is computed from that file; nothing was dropped or re-run within the dataset.

## Environment

| | |
| :--- | :--- |
| Machine | Grok Build cloud VM, Cloud Hypervisor guest |
| OS | Windows Server 2022 Datacenter 21H2, build 20348.6019 |
| CPU | Intel(R) Xeon(R) Platinum 8488C, 4 cores / 4 logical processors, 2400 MHz reported |
| RAM | 17,175,719,936 bytes (15.9 GiB); page file `C:\pagefile.sys` 2,944 MB |
| Disk | Red Hat VirtIO SCSI, C: NTFS, 255.7 GiB, 222.1 GiB free before the run |
| Stock compiler | `blood 0.0.30 (#29ac5249, store vintage #0a10e4f8)`, official `blood-0.0.30-windows-x86_64.zip`, SHA-256 `cd2afe5aeeb4a63d72cf7800b27bb349a99b069ddbae7592852778dbf9fddbec` (matches the release `SHA256SUMS.txt`). `blood.exe` SHA-256 `b140ce823490fffd26022b20d885490147b599a667d5eb3be40050dd8a7fad71` |
| Install method | `install.sh` (the README's quickstart) refuses Windows ("supported: macOS arm64, Linux x86_64, Linux arm64"). Used Blood's official Windows installer from the same tag instead: `install.ps1` from `v0.0.30` (SHA-256 `65312de2da87419dd4a60c38e50d41441c3e292e21a97235ced05e5b0eee9c50`), `powershell -File install.ps1 -Version 0.0.30`, installed to `%LOCALAPPDATA%\Programs\Blood` |
| C toolchain | LLVM 23.1.7 (`clang`, `lld-link`, `LLVM-C.dll` present), `winget install LLVM.LLVM --version 23.1.7`. Visual Studio Build Tools 2022 17.14.47 with MSVC 14.44.35207; Windows SDK 10.0.26100.0 |
| VEIN | `vein 0.2.1`, built from 2495abc3 as the README says: `blood pkg fetch && blood build --release vein_cli.main -o vein.exe` (23.6 s). Binary SHA-256 `d0881a00a68be7f3d6a8e29f0057d98c828075e091857357e0f7ca6d399e112e`, 3,278,848 bytes, run from `C:\bench\bin\vein.exe` |
| VEIN's compiler | Stock `blood` 0.0.30, the same binary as the stock runs. `vein doctor`: `compiler: …\Blood\bin\blood.exe (no vein-blood-driver was found beside the executable or in ~/.local/bin)`, `daemon: off (stock blood default)`, `library bundle: unused, stock blood does not take one`, `admission: 4 cpu slots` |
| `vein-blood-driver` | Not built: `patches/vein-driver.patch` does not apply to `v0.0.30` (see [Failed, skipped or not comparable](#failed-skipped-or-not-comparable)) |
| Other | git 2.56.1.windows.1, Python 3.12.10 with psutil 7.1.3 (harness), Git Bash 5.3.15 for the test suite. Microsoft Defender real-time protection on. Power plan Balanced. Windows Search, SysMain and Windows Update services stopped |

## Target workload

VEIN's own workspace at 2495abc3: 5 crates, 111 `.blood` files, 25,668 lines, plus the 5 locked packages from Blood `v0.0.30` (`html`, `http`, `schedule`, `tls`, `tls.io`). `docs/BENCHMARKS.md` describes a private workspace that is not in the repository, so it was not used.

- Build: `blood build --release vein_cli.main -o vein.exe`, producing a 3,278,848-byte executable.
- Check: `blood check`.
- 1-line edit: in `crates/vein-cli/src/cli.blood` line 10, the help title `vein - content-addressed build accelerator for Blood` becomes `vein - content-addressed build accelerator for Blood (bench edit)`. It changes the output binary.

## Setup

1. Installed the toolchain and Blood 0.0.30 (above).
2. `blood pkg fetch` (5 verified dependencies), then the release build of `vein_cli.main`.
3. Ran the test suite once as `CONTRIBUTING.md` says for Windows, from Git Bash with `VEIN_TEST_SHELL` pointing at Git Bash's `sh.exe`, after `blood build vein_fixture.main -o vein-fixture.exe`, using CI's wrapper `python .github/scripts/blood_test.py --timeout=60`: **399 picked, 399 executed, 399 passed, 0 failed, 0 refused** (182 s including the wrapper).
4. `git apply --check patches/vein-driver.patch` against Blood `v0.0.30` fails: 24 entries, 5 of them files that do not exist (`compiler/drive/daemon/{client,daemon_tests,server,state,wire}.blood`). VEIN therefore ran stock `blood`, its documented fallback.
5. Before timing, .NET native-image generation (`ngen.exe executeQueuedItems`) was run to completion; see [Runs outside the dataset](#runs-outside-the-dataset).

## Method

**Commands.** Every command ran from the worktree root:

```text
# stock
C:\Users\Docker\AppData\Local\Programs\Blood\bin\blood.exe build --release vein_cli.main -o vein.exe
C:\Users\Docker\AppData\Local\Programs\Blood\bin\blood.exe check
# VEIN
C:\bench\bin\vein.exe blood build --release vein_cli.main -o vein.exe
C:\bench\bin\vein.exe blood check
# scenario 7 server and clients
vein.exe serve --bind 127.0.0.1:7878 --dir C:\bench\state\remote-server      (no token: loopback)
VEIN_REMOTE_URL=http://127.0.0.1:7878 VEIN_REMOTE_WRITE=1 vein.exe blood build --release vein_cli.main -o vein.exe   (seed)
VEIN_REMOTE_URL=http://127.0.0.1:7878 vein.exe blood build --release vein_cli.main -o vein.exe                      (pull)
```

**Environment of each command.** All inherited `BLOOD_*` and `VEIN_*` variables removed; `PATH` = Blood `bin`, `C:\Program Files\LLVM\bin`, then the inherited PATH; `VEIN_HOME=C:\bench\state\vein`; `VEIN_LOG=1` for both configurations (Blood ignores it). `BLOOD_JOBS` was not set (see [Job counts](#job-counts-blood_jobs)). `VEIN_OBJ_CACHE` was not set; at this commit VEIN then leaves `BLOOD_OBJ_CACHE` alone, so both configurations used Blood's default object cache `%LOCALAPPDATA%\blood\cache\objs`.

**Fresh state.** Each configuration's flow in each round starts with: no `blood`, `vein`, `clang` or `lld-link` process running; delete everything under `%LOCALAPPDATA%\blood\cache` except `v1\pkgs` (fetched package sources), which removes Blood's shared object cache `objs\`, `toolchain\`, `plan.key`, `.prune.lock` and all per-checkout compiler stores `v1\ws\…`; delete Blood temp leftovers in `%TEMP%`; delete the whole VEIN store `C:\bench\state\vein`. Worktrees are created with `git worktree add --detach <path> 2495abc3` under `C:\bench\w` and never reused. Not reset: the OS file cache, `v1\pkgs`, and Blood's jobserver directory.

**Scenarios.** Per round and configuration, in this order:

| # | CSV name | What ran |
| :--- | :--- | :--- |
| 1 | `first_build` | First build (완전 첫 빌드): after the fresh-state reset, in a new worktree. VEIN: miss into an empty store |
| 2 | `edit_rebuild` | Apply the 1-line edit in the same worktree, same build command |
| 3 | `noop_rebuild` | Same build command again, nothing changed |
| 4 | `fresh_wt_build` | After a fresh-state reset: build in new worktree A (`prime_build`), `check` in A (`prime_check`), then build in new worktree B of the same commit. VEIN's store holds A's results. Stock `blood` has its own shared object cache from A's build, and an empty compiler store for B |
| 5 | `fresh_wt_check` | New worktree C, `check` |
| 6 | `parallel4`, `parallel4_wall` | Separate fresh-state reset, 4 new worktrees, 4 builds started together through a thread barrier. Wall = last finish − first start |
| 7 | `remote_push_first`, `remote_pull_empty_store` | New `vein serve` with an empty directory; fresh-state reset; new worktree; seed build (a first build that also uploads). Then a second fresh-state reset (empty local VEIN store, empty Blood cache) and a new worktree; pull build. Server stopped after each round |

**Order.** Rounds 1, 3, 5 ran stock first; rounds 2, 4 ran VEIN first. Parallel rounds alternate the same way. n = 5 for scenarios 1–5 and 7, n = 3 for scenario 6.

**Timing.** Wall clock with Python `time.perf_counter()` around `subprocess.run`, so process spawn is included. Before every measured command (or parallel group): wait for stray processes, pause 3 s, then sample CPU busy % over 1 s. Each row records that CPU %, the busiest process during it, psutil's `load1` (a 1-minute load-average emulation; Windows has no native load average), available memory before and minimum during the run, page-file use, the VEIN log line, and the SHA-256 and size of `vein.exe` after every build.

## Results

Medians in seconds, with min–max. "Stock ÷ VEIN" is stock median ÷ VEIN median. "VEIN vs stock" is VEIN median ÷ stock median − 1.

| # | Scenario | n (stock/VEIN) | Stock median (min–max) s | VEIN median (min–max) s | Stock ÷ VEIN | VEIN vs stock | VEIN disposition | Output byte-identical to stock |
| :-- | :-- | :-: | --: | --: | --: | --: | :-- | :-- |
| 1 | First build (no cache, no compiler DB, fresh worktree) | 5/5 | 23.234 (23.116–23.340) | 23.720 (23.658–23.968) | 0.98× | +2.1% | miss ×5 | yes (5/5) |
| 2 | Same worktree, 1-line edit rebuild | 5/5 | 3.601 (3.504–3.684) | 3.730 (3.710–3.899) | 0.97× | +3.6% | miss ×5 | yes (5/5) |
| 3 | Same worktree, no-change rebuild | 5/5 | 0.790 (0.775–0.820) | 0.038 (0.037–0.048) | 20.79× | −95.2% | hit ×5 | yes (5/5) |
| 4 | Fresh worktree release build; cache populated from another worktree of the same commit | 5/5 | 7.248 (7.109–7.341) | 0.673 (0.668–0.676) | 10.77× | −90.7% | hit ×5 | yes (5/5) |
| 5 | Fresh worktree `blood check`; cache populated from another worktree | 5/5 | 6.630 (6.532–6.769) | 0.613 (0.609–0.688) | 10.82× | −90.8% | hit ×5 | no artifact |
| 6 | 4 fresh worktrees of the same commit building at once, nothing cached, wall time | 3/3 | 87.530 (86.946–87.725) | 23.859 (23.857–23.875) | 3.67× | −72.7% | miss ×3, coalesced ×9 (1 miss per round) | yes (12/12) |
| 7 | Remote cache pull over loopback, empty local store, fresh worktree | –/5 | no stock row; see below | 0.993 (0.971–1.040) | – | – | remote-hit ×5 | yes (5/5) |

Scenario 7 has no stock equivalent. For reference, the same fresh-worktree release build took a stock median of 7.248 s when another worktree had already built the commit (scenario 4) and 23.234 s as a first build (scenario 1).

### Auxiliary rows

| Scenario | Config | n | Median s | Min s | Max s | VEIN disposition | Byte-identical to stock |
| :-- | :-- | --: | --: | --: | --: | :-- | :-- |
| `prime_build` (scenario 4/5 setup: build in worktree A) | stock | 5 | 23.094 | 23.013 | 23.194 | – | reference |
| `prime_build` | VEIN | 5 | 23.616 | 23.577 | 23.788 | miss ×5 | yes (5/5) |
| `prime_check` (`check` in A right after its build) | stock | 5 | 6.396 | 6.323 | 6.433 | – | no artifact |
| `prime_check` | VEIN | 5 | 6.264 | 6.152 | 6.309 | miss ×5 | no artifact |
| `parallel4` individual jobs | stock | 12 | 86.413 | 53.709 | 87.720 | – | reference |
| `parallel4` individual jobs | VEIN | 12 | 23.844 | 23.764 | 23.865 | miss ×3, coalesced ×9 | yes (12/12) |
| `remote_push_first` (first build plus upload to loopback `vein serve`) | VEIN | 5 | 24.005 | 23.821 | 24.243 | miss ×5 | yes (5/5) |

### Every run

| Scenario | Config | Seconds in round order (VEIN disposition) |
| :-- | :-- | :-- |
| `first_build` | stock | r1 23.155; r2 23.234; r3 23.287; r4 23.116; r5 23.340 |
| `first_build` | VEIN | r1 23.968 miss; r2 23.720 miss; r3 23.668 miss; r4 23.737 miss; r5 23.658 miss |
| `edit_rebuild` | stock | r1 3.504; r2 3.591; r3 3.601; r4 3.684; r5 3.679 |
| `edit_rebuild` | VEIN | r1 3.710 miss; r2 3.732 miss; r3 3.721 miss; r4 3.730 miss; r5 3.899 miss |
| `noop_rebuild` | stock | r1 0.775; r2 0.805; r3 0.790; r4 0.779; r5 0.820 |
| `noop_rebuild` | VEIN | r1 0.037 hit; r2 0.048 hit; r3 0.038 hit; r4 0.037 hit; r5 0.038 hit |
| `prime_build` | stock | r1 23.194; r2 23.072; r3 23.094; r4 23.162; r5 23.013 |
| `prime_build` | VEIN | r1 23.760 miss; r2 23.597 miss; r3 23.616 miss; r4 23.788 miss; r5 23.577 miss |
| `prime_check` | stock | r1 6.433; r2 6.396; r3 6.348; r4 6.323; r5 6.410 |
| `prime_check` | VEIN | r1 6.152 miss; r2 6.309 miss; r3 6.277 miss; r4 6.264 miss; r5 6.200 miss |
| `fresh_wt_build` | stock | r1 7.341; r2 7.239; r3 7.253; r4 7.109; r5 7.248 |
| `fresh_wt_build` | VEIN | r1 0.676 hit; r2 0.668 hit; r3 0.673 hit; r4 0.676 hit; r5 0.669 hit |
| `fresh_wt_check` | stock | r1 6.769; r2 6.646; r3 6.630; r4 6.532; r5 6.604 |
| `fresh_wt_check` | VEIN | r1 0.609 hit; r2 0.613 hit; r3 0.623 hit; r4 0.612 hit; r5 0.688 hit |
| `parallel4` | stock | r1j1 86.938; r1j2 86.527; r1j3 85.738; r1j4 54.681; r2j1 87.720; r2j2 86.942; r2j3 53.709; r2j4 86.702; r3j1 54.051; r3j2 85.391; r3j3 87.501; r3j4 86.300 |
| `parallel4_wall` | stock | r1 86.946; r2 87.725; r3 87.530 |
| `parallel4` | VEIN | r1j1 23.856 coalesced; r1j2 23.859 coalesced; r1j3 23.865 coalesced; r1j4 23.786 miss; r2j1 23.840 coalesced; r2j2 23.824 coalesced; r2j3 23.768 miss; r2j4 23.831 coalesced; r3j1 23.764 miss; r3j2 23.850 coalesced; r3j3 23.852 coalesced; r3j4 23.848 coalesced |
| `parallel4_wall` | VEIN | r1 23.875; r2 23.857; r3 23.859 |
| `remote_push_first` | VEIN | r1 23.821 miss; r2 24.145 miss; r3 24.243 miss; r4 24.005 miss; r5 24.002 miss |
| `remote_pull_empty_store` | VEIN | r1 1.040 remote-hit; r2 0.986 remote-hit; r3 0.993 remote-hit; r4 0.971 remote-hit; r5 0.997 remote-hit |

### VEIN's own timing (`VEIN_LOG=1`, medians in ms, min–max in parentheses)

| Scenario | total | toolchain | inputs | compile | publish | overlap |
| :-- | --: | --: | --: | --: | --: | --: |
| `first_build` (miss) | 23,705 (23,641–23,950) | 12 (11–13) | 631 (616–681) | 23,023 (22,941–23,196) | 37 (36–37) | 316 (306–695) |
| `edit_rebuild` (miss) | 3,719 (3,697–3,889) | 12 (11–12) | 17 (17–26) | 3,619 (3,612–3,794) | 26 (26–30) | 0 |
| `noop_rebuild` (hit) | 30 (28–39) | 12 (11–13) | 14 (14–25) | 0 | 0 | 0 |
| `prime_build` (miss) | 23,603 (23,562–23,774) | 12 (11–12) | 578 (572–587) | 22,957 (22,899–23,128) | 37 (36–44) | 276 (273–322) |
| `prime_check` (miss) | 6,255 (6,126–6,300) | 12 (11–12) | 5 | 6,200 (6,069–6,242) | 28 (25–64) | 0 |
| `fresh_wt_build` (hit) | 665 (659–668) | 12 (11–12) | 650 (644–653) | 0 | 0 | 0 |
| `fresh_wt_check` (hit) | 604 (599–679) | 12 | 589 (584–664) | 0 | 0 | 0 |
| `parallel4` miss | 23,746 (23,731–23,765) | 30 (14–33) | 680 (638–684) | 22,995 (22,980–23,018) | 37 | 310 (302–311) |
| `parallel4` coalesced | 23,809 (23,793–23,833) | 14 (11–18) | 22 (13–40) | 0 | 0 | 0 |
| `remote_push_first` (miss + upload) | 23,992 (23,808–24,231) | 267 (264–270) | 582 (580–621) | 23,034 (22,806–23,235) | 104 (95–213) | 0 |
| `remote_pull_empty_store` (remote-hit) | 980 (958–1,026) | 265 (263–270) | 624 (623–677) | 0 | 0 | 0 |

`admit` was 0–2 ms and `hydrate` and `snapshot` were 0 ms in every run. On Windows at this commit, a fresh-worktree hit spends about 0.65 s of its 0.67 s hashing the workspace (`inputs`), and a remote hit also hashes the toolchain first (about 0.27 s) because the toolchain summary is gone after the fresh-state reset.

## Byte identity

- Stock: 37 builds, one hash per source state. The 27 builds of the unedited commit (5 `first_build`, 5 `prime_build`, 5 `fresh_wt_build`, 12 `parallel4`) all produced `d0881a00a68be7f3d6a8e29f0057d98c828075e091857357e0f7ca6d399e112e`. The 10 stock builds after the edit (5 `edit_rebuild`, 5 `noop_rebuild`) all produced `07bf3974bfd6d42cfeb1117b11fda9348d5500b94ed3a223e75767f4c2970a62`. Every output was 3,278,848 bytes.
- VEIN: all 47 VEIN builds match the stock hash for the same source: 37 unedited (5 first-build misses, 5 `prime_build` misses, 5 fresh-worktree hits, 12 parallel jobs with 3 misses and 9 coalesced, 5 remote-seed misses, 5 remote hits) and 10 edited (5 edit misses, 5 no-change hits).
- `check` produces no artifact; all 20 `check` runs exited 0.

## Job counts (`BLOOD_JOBS`)

`BLOOD_JOBS` was unset for every timed run. After the timed run, a separate diagnostic (not in the CSV) read the environment of each `blood.exe` process and counted concurrent `clang.exe` processes, with the same fresh-state reset:

| Case | `blood.exe` saw `BLOOD_JOBS` | Peak concurrent `clang.exe` |
| :--- | :--- | :--- |
| Solo first build, stock | unset (Blood's own default) | 4 |
| Solo first build, VEIN | `4` (set by VEIN) | 4 |
| 4 parallel builds, stock | unset in all 4 processes | not sampled |
| 4 parallel builds, VEIN | `4` in the one process that compiled (the other three coalesced and ran no compiler) | not sampled |

On this host the job count stock Blood chose and the one VEIN set produced the same observed clang parallelism for a solo build. The first-build gap (VEIN +2.1%, VEIN slower in all 5 rounds, paired differences +0.318 to +0.813 s) is therefore not explained by a job-count difference in this diagnostic. VEIN's log puts its first-build `compile` phase at a median of 23.023 s against a stock wall median of 23.234 s; this run does not isolate the cause of the remaining gap further. The 1-line edit shows the same direction (VEIN slower in all 5 rounds, +0.046 to +0.220 s).

## Failed, skipped or not comparable

- **`vein-blood-driver` could not be built.** The README's step 2 runs `scripts/sync-driver.sh`, which applies `patches/vein-driver.patch` to the Blood tag matching `blood --version`. Against `v0.0.30`, `git apply --check` fails on 24 entries. The CHANGELOG says the patch applies to Blood 0.0.22. All VEIN numbers here are VEIN running stock `blood` 0.0.30.
- **No scenario was skipped.** Remote cache support (`vein serve`, `VEIN_REMOTE_URL`) is present and documented at this commit.
- **Test suite:** 399 of 399 passed.
- **Not comparable with the README tables.** Those were measured on Blood 0.0.19 with `vein-blood-driver` and a different, private workspace.

## Runs outside the dataset

- **First attempt lost.** A first full run (04:37–05:03) was measured while Windows was busy with .NET native-image generation (`mscorsvw.exe` held about one core; CPU busy over the 1 s before each run was 25–50%). It was set aside, ngen was completed, and the full run was repeated (05:07–05:34) on an idle machine. At 05:40:49 the VM rebooted and came back with the disk reset to its earlier state: the toolchain, Blood, and every raw file of both runs were gone. Neither run's raw data survives, so neither is reported here. The toolchain was reinstalled (same versions and the same `blood.exe` and `vein.exe` SHA-256 as before), the test suite was run again (399/399 again), and the full run was repeated a third time (05:57–06:21). The numbers in this file are only from that third run.
- Before the reported run: the VEIN build, the test suite, and the post-run job-count diagnostic. None of these are in the medians.
- A one-round pilot of the harness was run before the first attempt; its files were lost in the same reset.

## Noise and load

- **Idle before each run:** CPU busy over the 1 s before each run was 0.0% median, 1.6% maximum (three runs above 1%: `MsMpEng.exe` or `System` as the busiest process).
- **load1 (psutil emulation) at start:** 0.00–6.11 in scenarios 1–3, 2.05–4.77 in scenarios 4–5, 2.53–10.28 in scenario 6, 5.41–8.14 in scenario 7. load1 is a decaying 1-minute average, so it stays high after the long builds; the CPU % column is the direct idle check.
- **Memory:** available memory before each run 13,471–13,807 MiB; lowest during any run 10,468 MiB; page-file use 0 MiB during every run.
- **Run-to-run spread, (max − min) ÷ median:** first build stock 1.0%, VEIN 1.3%; 1-line edit stock 5.0%, VEIN 5.1%; fresh-worktree build stock 3.2%, VEIN 1.2%; fresh-worktree check VEIN 12.9% (one run at 0.688 s, the other four 0.609–0.623 s); no-change rebuild VEIN 28.9% (one run at 0.048 s, the others 0.037–0.038 s); parallel wall stock 0.9%, VEIN 0.1%.
- **Parallel stock jobs:** in each round one of the four stock jobs finished in 53.7–54.7 s and the other three in 85.4–87.7 s, while wall time was stable (86.9–87.7 s). The cause was not investigated.
- **Defender real-time scanning** was on for every run, stock and VEIN alike.
- **Thermal:** not observable from the guest.

## Limits

- One VM, one workload, one day, 4 vCPUs. The Linux and macOS runs are separate machines.
- The OS file cache was warm in every run. "First build" means no Blood or VEIN cache and no compiler DB, with fetched package sources (`v1\pkgs`) kept.
- The remote server ran on loopback on the same 4 vCPUs: no network latency or bandwidth limit.
- n = 5 (3 for scenario 6) gives medians and ranges, not confidence intervals.
- The harness and per-run logs are not in this branch; the CSV holds every timed command with its VEIN log fields.
