# VEIN 2495abc3 vs stock Blood 0.0.30 on macOS (Apple silicon VM)

Measured on 2027-01-02, 04:36–05:04 PST (scenarios 1–7) and 05:17–05:23 PST (a supplementary edit set, see Method). One OS of a three-OS run; the other two OSes are measured by sibling runs with the same target and scenarios.

- VEIN: commit `2495abc39dd0c8b0d7042817324e4b27a729693d` (`vein 0.2.1`), unmodified.
- Stock compiler: official Blood 0.0.30 for macOS arm64.
- Target: VEIN's own workspace at that commit, `build --release vein_cli.main -o vein` (and `check` for scenario 5).
- Raw data: `2495abc3-macos.csv` (217 rows: 200 measured runs used in the tables, plus 17 pilot, validation and aborted-attempt rows that are listed but not used). The harness that produced it is in `2495abc3-macos-harness/`.

## Summary

All 200 measured runs exited 0. Every VEIN build output (57 binaries: misses, hits, coalesced jobs and remote hits) was byte-identical (SHA-256) to stock `blood`'s output for the same source. All 161 binaries produced by the three configurations ran (`vein --version` printed `vein 0.2.1`).

| # | Scenario | n | Stock `blood` median (min–max) | VEIN median (min–max) | stock ÷ VEIN | VEIN disposition | Identical |
| :-- | :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | First build | 5 | 10.814 s (9.755–13.464) | 6.878 s (6.370–8.232) | 1.57 | miss ×5 | 5/5 |
| 2 | 1-line edit rebuild, same worktree | 5 | 1.634 s (1.510–1.951) | 1.639 s (1.554–1.857) | 1.00 (+0.3%) | miss ×5 | 5/5 |
| 3 | No-change rebuild, same worktree | 5 | 0.053 s (0.048–0.069) | 0.009 s (0.008–0.019) | 5.89 | hit ×5 | 5/5 |
| 4 | Fresh worktree release build | 5 | 1.954 s (1.849–2.631) | 0.009 s (0.008–0.012) | 217 | hit ×5 | 5/5 |
| 5 | Fresh worktree `blood check` | 5 | 1.654 s (1.567–2.196) | 0.007 s (0.007–0.013) | 236 | hit ×5 | no artifact |
| 6 | 4 fresh worktrees at once, wall | 3 | 30.308 s (28.873–31.603) | 7.067 s (6.779–7.570) | 4.29 | miss ×3, coalesced ×9 | 12/12 |
| 7 | Remote pull, empty local store (loopback) vs stock first build | 5 | 10.434 s (10.154–10.777) | 0.181 s (0.158–0.231) | 57.7 | remote-hit ×5 | 5/5 |

What the data supports, and what it does not:

- **Scenario 1 is not a cache effect.** VEIN passes `BLOOD_JOBS=6` (the CPU count) to Blood. Stock Blood 0.0.30 sizes its workers from RAM on this 10 GiB VM: 3 LLVM workers (`min(cores, RAM_GiB / 3)`) and 5 query workers (`min(cores, RAM_GiB / 2)`). All three configurations used about the same CPU time (28–34 s user+sys per first build, apart from the four slow early runs listed under Problems); stock ran at about 2.9 cores of parallelism, VEIN and stock with `BLOOD_JOBS=6` at about 4.8. Against stock with `BLOOD_JOBS=6`, VEIN's first build was **7.4% slower** (6.878 s vs 6.404 s, medians) in the main set and **2.1% slower** (6.689 s vs 6.554 s) in the supplementary set. VEIN's own log attributes 81–134 ms per solo build miss to work outside the compiler (publish about 50–60 ms of it); the rest of the main-set gap is not explained by that log.
- **Scenario 2:** with the edit on line 18, VEIN's median was 0.3% above stock's and 2.0% below the `BLOOD_JOBS=6` control's, both inside the run-to-run spread. With the Linux run's edit (line 147, supplementary set), VEIN was 2.1% above stock (1.363 s vs 1.335 s) and 3.4% above the control (1.318 s); all 5 VEIN runs there were slower than all 5 control runs. VEIN's log attributes 58–73 ms per edit miss to work outside the compiler. So VEIN does not speed up a 1-line edit in the same worktree; it adds up to a few percent.
- **Scenarios 3–5 are cache hits** from VEIN's local store. Hits took 7–19 ms of wall time, including the harness's own process spawn; VEIN's own log reported 4–13 ms. Stock's fresh-worktree release build (1.954 s) is already much faster than its first build because Blood 0.0.30 shares compiled objects across checkouts in `~/.cache/blood/objs`; that is stock's default behaviour and was left on.
- **Scenario 6:** stock compiled the workspace four times (about 30 s of CPU per job). VEIN compiled it once per round (one miss with about 30 s of CPU) and the other three jobs waited and replayed it (at most 0.04 s of CPU each). The win is deduplication, not a faster compile: VEIN's wall time (7.067 s) is close to one solo VEIN first build (6.878 s).
- **Scenario 7** is a remote cache hit from `vein serve` on 127.0.0.1 into an empty VEIN store and an empty Blood cache. It compiled nothing. Loopback has no network latency or bandwidth limit, so this is a lower bound for a real network. Against other stock baselines: 38.3× vs stock with `BLOOD_JOBS=6` (6.936 s, same rounds), 10.8× vs the stock fresh-worktree build with a warm Blood cache (1.954 s, scenario 4 rounds), and 20× slower than a local hit (0.009 s).

## Environment

| | |
| :--- | :--- |
| Host | Grok Build cloud VM, `VirtualMac2,1`, macOS 26.6.2 (25G83), Darwin 25.6.0 arm64 |
| CPU | Apple M5 Pro (Virtual), 6 vCPUs (`hw.ncpu` 6) |
| RAM | 10 GiB (10,737,418,240 bytes); swap unused (`vm.swapusage` 0) |
| Disk | Apple VirtIO Block Media, 118.1 GB, APFS; 54 GiB free at start; Spotlight indexing disabled on `/` and the Data volume |
| C toolchain used by Blood | Xcode 27.2 (27B52), selected by `xcode-select`: Apple clang 21.0.0 (clang-2100.4.1.1), ld64 `ld-27106.1`, macOS SDK 27.2, target `arm64-apple-macosx15.0` (read from Blood's `cc-identity` cache). Command Line Tools 26.6 (Apple clang 21.0.0, clang-2100.1.1.101) are also installed; Blood did not use them. Both meet the README's Apple Clang 17+ floor |
| Stock compiler | `blood 0.0.30 (#76630ce8, store vintage #0a10e4f8)`, macos-arm64 archive SHA-256 `302e8fa1c7cdf15822870f8c4577eb7fd1f4796f06beedba6f545f2ac55007ed`, `blood` binary SHA-256 `f2e9986967b3ada0822e812c0e2bb3642258170ad10f06b35ed996df7ad625c8` |
| VEIN | `vein 0.2.1` built from 2495abc3 with Blood 0.0.30, SHA-256 `1db3b2bb5dc451adb8a765f1b06dc29678514b478cb39d58f760cf808d5cb852` (the same bytes as the benchmark target's output, since the target is VEIN itself) |
| VEIN's compiler | Stock `blood` 0.0.30. `vein-blood-driver` could not be built at this commit (see Problems). `vein doctor`: `compiler: ~/.blood/toolchains/v0.0.30/blood (no vein-blood-driver was found …)`, `daemon: off (stock blood default)`, `admission: 6 cpu slots, 2.0GiB headroom` |
| Other | git 2.56.0; Python 3.14.8 (harness) |

## Setup

```sh
curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh   # install.sh SHA-256 cdd8253594d966f67b63d1557c0444bbd19b5d3fd66b6fb05ff68571ceb50c7c
sh install.sh --version 0.0.30
export PATH="$HOME/.blood/bin:$PATH"

cd vein                                   # detached at 2495abc3
blood pkg fetch                           # "pkg: 5 verified dependencies", 22.8 s
blood build --release vein_cli.main -o vein
VEIN_INSTALL_DIR=<scratch> ./scripts/sync-driver.sh   # exit 1, see Problems
python3 .github/scripts/blood_test.py     # the CI test runner (wraps `blood test --json`)
```

Test suite, run once: **399 picked, 399 executed, 399 passed, 0 failed, 0 refused**, 0 cached; exit 0; 61.0 s wall.

## Target workload

VEIN's workspace at 2495abc3: 5 crates (`vein-cli`, `vein-core`, `vein-fixture`, `vein-runtime`, `vein-sys`), 111 tracked `.blood` files with 25,668 lines (64 files and 14,688 lines excluding `*_tests.blood`), plus 5 locked packages from the Blood repository (`html`, `http`, `schedule`, `tls`, `tls.io`). The release build produces `vein`, 2,875,585 bytes. `docs/BENCHMARKS.md` at this commit describes a private 22k-LOC Blood 0.0.19 workspace that is not in the repository, so it could not be used; the VEIN workspace was used instead, as requested.

The 1-line edit (scenario 2) changes one help-text line in `crates/vein-cli/src/cli.blood` (line 18):

```diff
-  du                       store disk usage
+  du                       store disk usage (bench edit)
```

It changes the binary (stock and VEIN both produce SHA-256 `7bec16559df29be1…` after it).

## Method

Configurations:

- **S**: stock `blood <args>`.
- **V**: `VEIN_LOG=1 vein blood <args>`, VEIN defaults otherwise (no driver, daemon off, `VEIN_FORK` unset, asynchronous publish). VEIN set `BLOOD_JOBS=6` and `BLOOD_OBJ_CACHE=~/.cache/vein/objs` for the compiler, as documented.
- **S6** (control, not requested): stock `BLOOD_JOBS=6 blood <args>`, the job count VEIN passes on this host. It isolates the effect of VEIN's job sizing from caching.

Every timed command ran with a fixed environment (`HOME`, `USER`, `LOGNAME`, `SHELL=/bin/zsh`, `PATH=$HOME/.blood/bin:/usr/bin:/bin:/usr/sbin:/sbin`, `TMPDIR`, `LANG=en_US.UTF-8`, plus `VEIN_LOG=1` for V and `BLOOD_JOBS=6` for S6), from the root of the worktree it built.

Fresh state, at the start of every configuration's round: all worktrees removed (`git worktree remove --force`, `git worktree prune`), `rm -rf ~/.cache/blood ~/.cache/vein`, then `~/.cache/blood/v1/pkgs` restored from a copy taken right after `blood pkg fetch` (the fetched dependency sources; a build adds `ffi-symbols` there, which the restore removes), then `sync`. Worktrees were created with `git worktree add --detach <path> 2495abc3…`. The OS page cache was not dropped.

Solo round (scenarios 1–5), per configuration, in this order:

1. worktree A: first build (`build --release vein_cli.main -o vein`)
2. A again, nothing changed (scenario 3)
3. new worktree B: release build (scenario 4; for V the store holds A's result)
4. A: `check` (fills VEIN's store with a check result; listed as `check_built_wt`)
5. new worktree C: `check` (scenario 5)
6. apply the 1-line edit in A, release build (scenario 2)

Parallel round (scenario 6): fresh state, 4 new worktrees, 4 builds started back to back (within milliseconds) and waited for together. Wall time is from the first start to the last exit.

Remote round (scenario 7): for V, fresh state, `vein serve --bind 127.0.0.1:7878 --dir <new empty dir>` (loopback, no token), then in worktree R1 `VEIN_REMOTE_URL=http://127.0.0.1:7878 VEIN_REMOTE_WRITE=1 vein blood build …` (push), then fresh state again except the server, new worktree R2, `VEIN_REMOTE_URL=http://127.0.0.1:7878 vein blood build …` (pull). For S and S6 in the same rounds: fresh state, new worktree R3, first build. The server held 2,836 KiB after each push.

Supplementary edit set (run after scenarios 1–7, because the Linux run of this benchmark used a different 1-line edit): per configuration and round, fresh state, new worktree A, first build (`first_build_pre_edit147`), no-change rebuild (`noop_pre_edit147`), then the Linux run's edit in A and a rebuild (`edit_rebuild_line147`). This is the Linux run's order. The edit, in `crates/vein-cli/src/cli.blood` line 147:

```diff
-        .Daemon => "usage: vein daemon <start|stop|status> (see vein --help)",
+        .Daemon => "usage: vein daemon start|stop|status (see vein --help)",
```

Stock and VEIN both produce SHA-256 `baad1cdad8155ac2…` after it. n = 5 per configuration, same rotation.

Order: configurations rotate each round (round 1: S, V, S6; round 2: V, S6, S; round 3: S6, S, V; round 4: S, V, S6; round 5: V, S6, S), the same in every phase. n = 5 per configuration for the solo, remote and supplementary sets, n = 3 for parallel.

Timing: Python `time.perf_counter()` around `subprocess.Popen` and `os.wait4` of the command (so the wall time includes process spawn); CPU time and peak RSS come from `wait4`'s rusage. The harness slept 5 s before every timed command. After every command it waited until no `blood`, `vein`, `clang` or `ld` process was left and no VEIN publish ticket (`~/.cache/vein/tmp/.vein-publish.*/ticket`) was pending, and recorded that wait as `bg_tail_s`. The detector's own floor is about 0.015–0.020 s (one `ps` call); VEIN misses showed a publish tail of about 0.07 s (median 0.071 s for first builds), which is not included in the VEIN times above.

Harness revisions: `2495abc3-macos-harness/bench.py` is the final revision, which ran the remote phase and the supplementary edit set (the last change only added that set). The solo and parallel phases ran with an earlier revision that differed only in the background wait: it counted any `.vein-publish.*` directory as pending (with or without a `ticket` file), gave up after 900 s by raising instead of recording `TIMEOUT` after 300 s, and did not record `leftover-lock-dir`. No solo or parallel run left a lock-only directory or came near the time limit, so the difference did not change any recorded value. `analyze.py` only reads the CSV.

Verification: SHA-256 of `vein` after every build, compared against stock's hash for the same source state; the produced binary was run with `--version`. VEIN dispositions come from its `VEIN_LOG=1` line on stderr.

Medians, minimums and maximums are over all runs in the measured phases. "stock ÷ VEIN" is stock median / VEIN median; percentages are VEIN median / stock median − 1.

## Problems, exclusions and noise

- **`vein-blood-driver` was not built.** The README's step 2 (`scripts/sync-driver.sh`, "recommended") fails at this commit: it clones Blood `v0.0.30` and `git apply --3way patches/vein-driver.patch` rejects hunks in 8 files (`compiler/drive/std_sysroot/std_sysroot_tests.blood`, `compiler/emit/shard/plan.blood`, `compiler/emit/std_archive/build.blood`, `compiler/emit/std_archive/filter.blood`, `compiler/emit/std_archive_tests.blood`, `compiler/query/ingest.blood`, `compiler/query/schema.blood`, `compiler/query/wave/engine.blood`); the script exits 1. The patch targets Blood 0.0.22 (CONTRIBUTING.md). All VEIN numbers here use stock `blood` 0.0.30 as VEIN's compiler. Blood 0.0.30 has also retired its daemon (`blood daemon` prints "`blood daemon` is retired"), so VEIN's daemon modes did not apply.
- **First VEIN build attempt failed (setup, not measured).** `blood build --release vein_cli.main -o vein` exited 1 after 60.2 s with "could not start clang". The VM had booted 4 minutes earlier; the first `/usr/bin/clang --version` call took 33 s (xcrun shim first run) and later calls took 0.01 s. The retry succeeded in 34.6 s.
- **iOS Simulator shut down.** An iPhone simulator (iOS 27.2, about 200 processes) was already booted on the VM. I shut it down (`xcrun simctl shutdown`) before the test suite and all measurements, to reduce background load. I booted it again between 05:04 and 05:11, after scenarios 1–7, and shut it down again at 05:13 before the supplementary edit set (see the next item). It was booted again after all measurements.
- **Supplementary edit set restarted.** Its first attempt started at 05:11:53 while the simulator was booting (load average 13.9); I stopped it during the first stock build (no time recorded; listed in the CSV as `phase=edit147-aborted`), shut the simulator down, waited until the 1-minute load average fell to 1.65, and restarted the set from round 1. The first build of the restarted set's round 1 (stock, 15.622 s against a median of 10.117 s) is the largest outlier in the data; it started about 4 minutes after the simulator shutdown.
- **Pilot round excluded from the tables.** One solo round (round 0, S and V) ran before the harness waited for VEIN's publish tickets and before the S6 control existed. Its 12 runs are in the CSV as `phase=pilot`; all exited 0, with the same hashes. Its values: S first build 11.553 s, V first build 6.797 s (miss), S/V no-change 0.054/0.007 s, S/V fresh-worktree build 2.282/0.007 s, S/V fresh-worktree check 1.877/0.006 s, S/V edit 1.752/1.774 s. Two more V runs (first build 8.188 s miss, check 2.776 s miss) checked the ticket detector; they are in the CSV as `phase=validation`.
- **Remote phase attempt 1 aborted and rerun.** After the first remote push, VEIN left `~/.cache/vein/tmp/.vein-publish.<…>.tmp/` containing only an empty `lock` file. The generation was in the local store and the server had the probe and blobs. My harness treated the directory as a pending publish and waited on it, so I stopped the phase and reran all 5 remote rounds from scratch with the harness fixed (a ticket counts as pending only while its `ticket` file exists, which is VEIN's own rule). The aborted attempt's stock run (10.840 s) and VEIN push (wall time not recorded; VEIN reported `total=7490ms`, miss) are in the CSV as `phase=remote-aborted`. The solo and parallel data were collected before and are unaffected.
- **VEIN leaves a lock-only publish directory after every remote push** (5/5 measured pushes plus the aborted one; 0 of the local misses). With `VEIN_REMOTE_WRITE=1`, `driver.blood` finishes the publish in the calling process before uploading, while the detached `vein __publish` child also tries to finish the same ticket; the directory left behind has no `ticket` file, and VEIN's `finish_publish_dir` deletes such directories on the next store access. It did not affect any result. Push wall times include the upload.
- **The first rounds were slower.** First builds in round 1: S 13.464 s, V 8.087 s, S6 7.705 s, against medians of 10.814, 6.878 and 6.404 s. Those three runs and V's round-2 first build (8.232 s) used 37–40 s of CPU time; every other first build used 28–34 s. The VM was about 20 minutes past boot. Stock first builds kept falling across the solo rounds (13.464, 11.445, 10.814, 10.295, 9.755 s); in the later remote phase, the same stock first build measured 10.154–10.777 s. Medians are reported; min–max shows the spread. Because the order rotates, each configuration has exactly one round-1 run per phase.
- **Load.** The 1-minute load average at run start ranged from 1.59 to 5.34 (median 2.49). On this VM it sat at about 1.7–2.3 with nothing running, and most of the rest is the harness's own previous build decaying (only 5 s of settle time); the parallel phase started at 3.57–5.34. `pmset -g therm` recorded no thermal, performance or CPU-power warnings at any phase boundary. Free memory was 81–84% at every run start; full compiles peaked at 1.0–1.4 GB RSS each; no swap was used. Contention from other tenants on the cloud host cannot be seen from inside the VM.
- **Parallel stock jobs are bimodal.** In every stock and S6 parallel round, one job finished at 11–15 s and the other three at 28–35 s within 0.1 s of each other, each after a full compile (28–33 s of CPU). This is how Blood schedules concurrent builds (it has a host-wide jobserver); it was not investigated further. Wall time is the reported metric.
- **Millisecond results.** Local hits took 4–13 ms inside VEIN (its `VEIN_LOG` total); the measured 7–19 ms includes process spawn and `wait4`. Ratios built on them (scenarios 3–5) change by tens of percent with a few milliseconds of difference (for example, V no-change ranged 0.008–0.019 s).
- **VEIN's own overhead on misses** (from its `VEIN_LOG` line, total minus compile): 81–134 ms per solo release-build miss (86–227 ms for the three misses in scenario 6), 58–73 ms per edit miss, 9–18 ms per `check` miss, 228–294 ms per remote push (about 150 ms of toolchain hashing on an empty store, plus publish and upload). These are VEIN's figures, not independent measurements.
- **Not run:** `vein bench`, the library bundle (`vein toolchain prime --deps`, which needs the driver) and `VEIN_WORKERS`. Nothing in scenarios 1–7 was skipped.

## Comparability with the other OS runs

The target and scenarios are the same as in the other OS runs. Known differences, from the Linux run's report on branch `bench/2495abc3-linux`:

- **Job count.** On this Mac (6 vCPUs, 10 GiB), stock Blood's RAM-based default is 3 LLVM workers while VEIN passes 6, so scenario 1 differs for a reason unrelated to caching. On the Linux VM (4 vCPUs, 15.6 GiB) the stock default and VEIN's value are both 4, and that report shows the same CPU÷wall for both. Compare first-build numbers across OSes with the `BLOOD_JOBS=6` control in mind.
- **Edit.** Scenario 2 here edits line 18 of `cli.blood`; the Linux run edited line 147. The supplementary set repeats the line-147 edit with the Linux run's order (first build, no-change, edit) for a like-for-like comparison.
- **Order within a round.** Here the edit is the last step and `check` is filled in worktree A; the Linux run edited before the fresh-worktree build and filled `check` in worktree B. In both, VEIN's store holds the unedited result before the fresh-worktree build.
- **Extra configuration.** This run adds the `BLOOD_JOBS=6` stock control; the Linux run has stock and VEIN only.
- **Environment variables.** Here `VEIN_LOG=1` was set only for VEIN commands; the Linux run set it for both (Blood ignores it).

## Tables generated from the CSV

Produced by `python3 2495abc3-macos-harness/analyze.py 2495abc3-macos.csv` from the rows with `included_in_summary=yes`. "S6" is stock `blood` with `BLOOD_JOBS=6`. In the per-job parallel rows, job numbers are worktree numbers, not finishing order.

### Headline table

| Scenario | n | Stock `blood` median (min–max) s | VEIN median (min–max) s | stock ÷ VEIN | VEIN vs stock | VEIN disposition | VEIN output = stock (SHA-256) | Stock + `BLOOD_JOBS=6` median (min–max) s |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- | ---: |
| 1. First build (empty caches, fresh worktree) | 5/5 | 10.814 (9.755–13.464) | 6.878 (6.370–8.232) | 1.57 | -36.4% | miss ×5 | 5/5 | 6.404 (6.128–7.705) |
| 2. 1-line edit rebuild, same worktree | 5/5 | 1.634 (1.510–1.951) | 1.639 (1.554–1.857) | 1.00 | +0.3% | miss ×5 | 5/5 | 1.672 (1.504–1.727) |
| 3. No-change rebuild, same worktree | 5/5 | 0.053 (0.048–0.069) | 0.009 (0.008–0.019) | 5.89 | -83.0% | hit ×5 | 5/5 | 0.057 (0.052–0.069) |
| 4. Fresh worktree release build (VEIN store filled by worktree A) | 5/5 | 1.954 (1.849–2.631) | 0.009 (0.008–0.012) | 217.11 | -99.5% | hit ×5 | 5/5 | 1.899 (1.814–2.230) |
| 5. Fresh worktree `blood check` (VEIN store filled by worktree A) | 5/5 | 1.654 (1.567–2.196) | 0.007 (0.007–0.013) | 236.29 | -99.6% | hit ×5 | no artifact | 1.531 (1.469–1.905) |
| 6. 4 fresh worktrees building at once, wall time (empty caches) | 3/3 | 30.308 (28.873–31.603) | 7.067 (6.779–7.570) | 4.29 | -76.7% | coalesced ×9, miss ×3 (12 jobs) | 12/12 | 33.229 (32.041–34.627) |
| 7. Remote pull over loopback, empty local store vs stock first build | 5/5 | 10.434 (10.154–10.777) | 0.181 (0.158–0.231) | 57.65 | -98.3% | remote-hit ×5 | 5/5 | 6.936 (6.527–7.056) |

### Supplementary comparisons

| Comparison | n | Stock median (min–max) s | VEIN median (min–max) s | stock ÷ VEIN | VEIN vs stock | VEIN disposition |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| First build vs stock with `BLOOD_JOBS=6` (same job count VEIN passes) | 5/5 | 6.404 (6.128–7.705) | 6.878 (6.370–8.232) | 0.93 | +7.4% | miss ×5 |
| 1-line edit vs stock with `BLOOD_JOBS=6` | 5/5 | 1.672 (1.504–1.727) | 1.639 (1.554–1.857) | 1.02 | -2.0% | miss ×5 |
| `blood check` in the already-built worktree (fills VEIN store for scenario 5) | 5/5 | 1.616 (1.535–2.163) | 1.595 (1.450–1.862) | 1.01 | -1.3% | miss ×5 |
| Remote push: first build with `VEIN_REMOTE_WRITE=1` vs stock first build (same rounds) | 5/5 | 10.434 (10.154–10.777) | 6.955 (6.644–7.619) | 1.50 | -33.3% | miss ×5 |
| Remote pull vs stock with `BLOOD_JOBS=6` first build (same rounds) | 5/5 | 6.936 (6.527–7.056) | 0.181 (0.158–0.231) | 38.32 | -97.4% | remote-hit ×5 |
| Remote pull vs stock fresh-worktree build with warm Blood cache (scenario 4 stock, other rounds) | 5/5 | 1.954 (1.849–2.631) | 0.181 (0.158–0.231) | 10.80 | -90.7% | remote-hit ×5 |
| Remote pull vs local fresh-worktree hit (scenario 4 VEIN, other rounds) | 5/5 | local hit 0.009 (0.008–0.012) | remote hit 0.181 (0.158–0.231) | 0.050 | +1911.1% | remote-hit vs hit |
| Supplementary set: 1-line edit from the Linux run (`cli.blood` line 147), first build → no-change → edit | 5/5 | 1.335 (1.297–1.744) | 1.363 (1.350–1.552) | 0.98 | +2.1% | miss ×5 |
| Supplementary set: same edit vs stock with `BLOOD_JOBS=6` | 5/5 | 1.318 (1.277–1.333) | 1.363 (1.350–1.552) | 0.97 | +3.4% | miss ×5 |
| Supplementary set: its first build | 5/5 | 10.117 (9.805–15.622) | 6.689 (6.331–6.943) | 1.51 | -33.9% | miss ×5 |
| Supplementary set: its first build vs stock with `BLOOD_JOBS=6` | 5/5 | 6.554 (6.413–6.825) | 6.689 (6.331–6.943) | 0.98 | +2.1% | miss ×5 |
| Supplementary set: its no-change rebuild | 5/5 | 0.061 (0.048–0.072) | 0.008 (0.007–0.018) | 7.62 | -86.9% | hit ×5 |

### Every scenario and configuration

| Scenario | Config | n | Median s | Min s | Max s | max/min | Exit codes | Disposition | SHA-256 (first 16) | = stock |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- | :--- | :--- |
| `first_build` | S | 5 | 10.814 | 9.755 | 13.464 | 1.38 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `first_build` | S6 | 5 | 6.404 | 6.128 | 7.705 | 1.26 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `first_build` | V | 5 | 6.878 | 6.370 | 8.232 | 1.29 | 0×5 | miss ×5 | `1db3b2bb5dc451ad`×5 | 5/5 |
| `noop_rebuild` | S | 5 | 0.053 | 0.048 | 0.069 | 1.44 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `noop_rebuild` | S6 | 5 | 0.057 | 0.052 | 0.069 | 1.33 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `noop_rebuild` | V | 5 | 0.009 | 0.008 | 0.019 | 2.38 | 0×5 | hit ×5 | `1db3b2bb5dc451ad`×5 | 5/5 |
| `fresh_wt_build` | S | 5 | 1.954 | 1.849 | 2.631 | 1.42 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `fresh_wt_build` | S6 | 5 | 1.899 | 1.814 | 2.230 | 1.23 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `fresh_wt_build` | V | 5 | 0.009 | 0.008 | 0.012 | 1.50 | 0×5 | hit ×5 | `1db3b2bb5dc451ad`×5 | 5/5 |
| `check_built_wt` | S | 5 | 1.616 | 1.535 | 2.163 | 1.41 | 0×5 | - | - | - |
| `check_built_wt` | S6 | 5 | 1.490 | 1.431 | 1.894 | 1.32 | 0×5 | - | - | - |
| `check_built_wt` | V | 5 | 1.595 | 1.450 | 1.862 | 1.28 | 0×5 | miss ×5 | - | no artifact |
| `fresh_wt_check` | S | 5 | 1.654 | 1.567 | 2.196 | 1.40 | 0×5 | - | - | - |
| `fresh_wt_check` | S6 | 5 | 1.531 | 1.469 | 1.905 | 1.30 | 0×5 | - | - | - |
| `fresh_wt_check` | V | 5 | 0.007 | 0.007 | 0.013 | 1.86 | 0×5 | hit ×5 | - | no artifact |
| `edit_rebuild` | S | 5 | 1.634 | 1.510 | 1.951 | 1.29 | 0×5 | - | `7bec16559df29be1`×5 | - |
| `edit_rebuild` | S6 | 5 | 1.672 | 1.504 | 1.727 | 1.15 | 0×5 | - | `7bec16559df29be1`×5 | - |
| `edit_rebuild` | V | 5 | 1.639 | 1.554 | 1.857 | 1.19 | 0×5 | miss ×5 | `7bec16559df29be1`×5 | 5/5 |
| `parallel4_job1` | S | 3 | 28.837 | 15.022 | 30.289 | 2.02 | 0×3 | - | `1db3b2bb5dc451ad`×3 | - |
| `parallel4_job1` | S6 | 3 | 14.392 | 11.360 | 33.169 | 2.92 | 0×3 | - | `1db3b2bb5dc451ad`×3 | - |
| `parallel4_job1` | V | 3 | 7.046 | 6.779 | 7.568 | 1.12 | 0×3 | coalesced ×2, miss ×1 | `1db3b2bb5dc451ad`×3 | 3/3 |
| `parallel4_job2` | S | 3 | 30.308 | 28.837 | 31.563 | 1.09 | 0×3 | - | `1db3b2bb5dc451ad`×3 | - |
| `parallel4_job2` | S6 | 3 | 33.169 | 32.041 | 34.624 | 1.08 | 0×3 | - | `1db3b2bb5dc451ad`×3 | - |
| `parallel4_job2` | V | 3 | 7.064 | 6.745 | 7.541 | 1.12 | 0×3 | coalesced ×2, miss ×1 | `1db3b2bb5dc451ad`×3 | 3/3 |
| `parallel4_job3` | S | 3 | 28.873 | 14.406 | 31.569 | 2.19 | 0×3 | - | `1db3b2bb5dc451ad`×3 | - |
| `parallel4_job3` | S6 | 3 | 33.229 | 32.035 | 34.627 | 1.08 | 0×3 | - | `1db3b2bb5dc451ad`×3 | - |
| `parallel4_job3` | V | 3 | 7.067 | 6.779 | 7.570 | 1.12 | 0×3 | coalesced ×3 | `1db3b2bb5dc451ad`×3 | 3/3 |
| `parallel4_job4` | S | 3 | 30.292 | 13.700 | 31.603 | 2.31 | 0×3 | - | `1db3b2bb5dc451ad`×3 | - |
| `parallel4_job4` | S6 | 3 | 32.038 | 11.923 | 34.622 | 2.90 | 0×3 | - | `1db3b2bb5dc451ad`×3 | - |
| `parallel4_job4` | V | 3 | 7.064 | 6.739 | 7.555 | 1.12 | 0×3 | coalesced ×2, miss ×1 | `1db3b2bb5dc451ad`×3 | 3/3 |
| `parallel4_wall` | S | 3 | 30.308 | 28.873 | 31.603 | 1.09 | 0×3 | - | - | - |
| `parallel4_wall` | S6 | 3 | 33.229 | 32.041 | 34.627 | 1.08 | 0×3 | - | - | - |
| `parallel4_wall` | V | 3 | 7.067 | 6.779 | 7.570 | 1.12 | 0×3 | - | - | no artifact |
| `remote_stock_first` | S | 5 | 10.434 | 10.154 | 10.777 | 1.06 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `remote_stock_first` | S6 | 5 | 6.936 | 6.527 | 7.056 | 1.08 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `remote_push_first` | V | 5 | 6.955 | 6.644 | 7.619 | 1.15 | 0×5 | miss ×5 | `1db3b2bb5dc451ad`×5 | 5/5 |
| `remote_pull_empty_store` | V | 5 | 0.181 | 0.158 | 0.231 | 1.46 | 0×5 | remote-hit ×5 | `1db3b2bb5dc451ad`×5 | 5/5 |
| `first_build_pre_edit147` | S | 5 | 10.117 | 9.805 | 15.622 | 1.59 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `first_build_pre_edit147` | S6 | 5 | 6.554 | 6.413 | 6.825 | 1.06 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `first_build_pre_edit147` | V | 5 | 6.689 | 6.331 | 6.943 | 1.10 | 0×5 | miss ×5 | `1db3b2bb5dc451ad`×5 | 5/5 |
| `noop_pre_edit147` | S | 5 | 0.061 | 0.048 | 0.072 | 1.50 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `noop_pre_edit147` | S6 | 5 | 0.054 | 0.050 | 0.071 | 1.42 | 0×5 | - | `1db3b2bb5dc451ad`×5 | - |
| `noop_pre_edit147` | V | 5 | 0.008 | 0.007 | 0.018 | 2.57 | 0×5 | hit ×5 | `1db3b2bb5dc451ad`×5 | 5/5 |
| `edit_rebuild_line147` | S | 5 | 1.335 | 1.297 | 1.744 | 1.34 | 0×5 | - | `baad1cdad8155ac2`×5 | - |
| `edit_rebuild_line147` | S6 | 5 | 1.318 | 1.277 | 1.333 | 1.04 | 0×5 | - | `baad1cdad8155ac2`×5 | - |
| `edit_rebuild_line147` | V | 5 | 1.363 | 1.350 | 1.552 | 1.15 | 0×5 | miss ×5 | `baad1cdad8155ac2`×5 | 5/5 |

### All runs (seconds, in round order)

| Scenario | Config | Runs |
| :--- | :---: | :--- |
| `first_build` | S | r1: 13.464, r2: 11.445, r3: 10.814, r4: 10.295, r5: 9.755 |
| `first_build` | S6 | r1: 7.705, r2: 6.427, r3: 6.404, r4: 6.280, r5: 6.128 |
| `first_build` | V | r1: 8.087, r2: 8.232, r3: 6.878, r4: 6.419, r5: 6.370 |
| `noop_rebuild` | S | r1: 0.069, r2: 0.049, r3: 0.053, r4: 0.048, r5: 0.053 |
| `noop_rebuild` | S6 | r1: 0.057, r2: 0.053, r3: 0.052, r4: 0.069, r5: 0.060 |
| `noop_rebuild` | V | r1: 0.008, r2: 0.009, r3: 0.008, r4: 0.018, r5: 0.019 |
| `fresh_wt_build` | S | r1: 2.631, r2: 2.071, r3: 1.945, r4: 1.849, r5: 1.954 |
| `fresh_wt_build` | S6 | r1: 2.230, r2: 1.899, r3: 1.901, r4: 1.814, r5: 1.870 |
| `fresh_wt_build` | V | r1: 0.008, r2: 0.009, r3: 0.009, r4: 0.012, r5: 0.012 |
| `check_built_wt` | S | r1: 2.163, r2: 1.535, r3: 1.616, r4: 1.616, r5: 1.606 |
| `check_built_wt` | S6 | r1: 1.894, r2: 1.490, r3: 1.553, r4: 1.454, r5: 1.431 |
| `check_built_wt` | V | r1: 1.862, r2: 1.600, r3: 1.595, r4: 1.524, r5: 1.450 |
| `fresh_wt_check` | S | r1: 2.196, r2: 1.726, r3: 1.650, r4: 1.567, r5: 1.654 |
| `fresh_wt_check` | S6 | r1: 1.905, r2: 1.531, r3: 1.732, r4: 1.472, r5: 1.469 |
| `fresh_wt_check` | V | r1: 0.007, r2: 0.007, r3: 0.007, r4: 0.013, r5: 0.010 |
| `edit_rebuild` | S | r1: 1.951, r2: 1.658, r3: 1.634, r4: 1.510, r5: 1.566 |
| `edit_rebuild` | S6 | r1: 1.727, r2: 1.672, r3: 1.676, r4: 1.617, r5: 1.504 |
| `edit_rebuild` | V | r1: 1.857, r2: 1.675, r3: 1.639, r4: 1.571, r5: 1.554 |
| `parallel4_job1` | S | r1: 28.837, r2: 30.289, r3: 15.022 |
| `parallel4_job1` | S6 | r1: 14.392, r2: 33.169, r3: 11.360 |
| `parallel4_job1` | V | r1: 7.568, r2: 6.779, r3: 7.046 |
| `parallel4_job2` | S | r1: 28.837, r2: 30.308, r3: 31.563 |
| `parallel4_job2` | S6 | r1: 34.624, r2: 33.169, r3: 32.041 |
| `parallel4_job2` | V | r1: 7.541, r2: 6.745, r3: 7.064 |
| `parallel4_job3` | S | r1: 28.873, r2: 14.406, r3: 31.569 |
| `parallel4_job3` | S6 | r1: 34.627, r2: 33.229, r3: 32.035 |
| `parallel4_job3` | V | r1: 7.570, r2: 6.779, r3: 7.067 |
| `parallel4_job4` | S | r1: 13.700, r2: 30.292, r3: 31.603 |
| `parallel4_job4` | S6 | r1: 34.622, r2: 11.923, r3: 32.038 |
| `parallel4_job4` | V | r1: 7.555, r2: 6.739, r3: 7.064 |
| `parallel4_wall` | S | r1: 28.873, r2: 30.308, r3: 31.603 |
| `parallel4_wall` | S6 | r1: 34.627, r2: 33.229, r3: 32.041 |
| `parallel4_wall` | V | r1: 7.570, r2: 6.779, r3: 7.067 |
| `remote_stock_first` | S | r1: 10.154, r2: 10.434, r3: 10.777, r4: 10.656, r5: 10.178 |
| `remote_stock_first` | S6 | r1: 6.555, r2: 6.527, r3: 7.056, r4: 6.997, r5: 6.936 |
| `remote_push_first` | V | r1: 6.752, r2: 6.955, r3: 6.644, r4: 6.956, r5: 7.619 |
| `remote_pull_empty_store` | V | r1: 0.161, r2: 0.181, r3: 0.158, r4: 0.231, r5: 0.182 |
| `first_build_pre_edit147` | S | r1: 15.622, r2: 10.117, r3: 10.742, r4: 9.805, r5: 9.992 |
| `first_build_pre_edit147` | S6 | r1: 6.825, r2: 6.413, r3: 6.419, r4: 6.682, r5: 6.554 |
| `first_build_pre_edit147` | V | r1: 6.331, r2: 6.571, r3: 6.824, r4: 6.689, r5: 6.943 |
| `noop_pre_edit147` | S | r1: 0.063, r2: 0.061, r3: 0.072, r4: 0.048, r5: 0.054 |
| `noop_pre_edit147` | S6 | r1: 0.071, r2: 0.054, r3: 0.050, r4: 0.050, r5: 0.066 |
| `noop_pre_edit147` | V | r1: 0.007, r2: 0.018, r3: 0.011, r4: 0.008, r5: 0.007 |
| `edit_rebuild_line147` | S | r1: 1.297, r2: 1.317, r3: 1.335, r4: 1.744, r5: 1.470 |
| `edit_rebuild_line147` | S6 | r1: 1.318, r2: 1.331, r3: 1.279, r4: 1.333, r5: 1.277 |
| `edit_rebuild_line147` | V | r1: 1.357, r2: 1.423, r3: 1.363, r4: 1.552, r5: 1.350 |

### Stock reference hashes

- base: `1db3b2bb5dc451adb8a765f1b06dc29678514b478cb39d58f760cf808d5cb852`
- edit: `7bec16559df29be13d048f1f588e40302361ed5dc4fff6cabe2623b162f736a5`
- edit147: `baad1cdad8155ac2e98557e6f2cd0fd26541fa356d6a2ae8bb4b474f53ac893b`

### Publish tail after VEIN runs (s)

- `first_build`: median 0.071, max 0.083 (n=5)
- `noop_rebuild`: median 0.020, max 0.027 (n=5)
- `fresh_wt_build`: median 0.019, max 0.020 (n=5)
- `check_built_wt`: median 0.064, max 0.076 (n=5)
- `fresh_wt_check`: median 0.019, max 0.027 (n=5)
- `edit_rebuild`: median 0.066, max 0.075 (n=5)
- `parallel4_job1`: median 0.017, max 0.017 (n=3)
- `parallel4_job2`: median 0.017, max 0.017 (n=3)
- `parallel4_job3`: median 0.017, max 0.017 (n=3)
- `parallel4_job4`: median 0.017, max 0.017 (n=3)
- `parallel4_wall`: median 0.017, max 0.017 (n=3)
- `remote_push_first`: median 0.017, max 0.020 (n=5)
- `remote_pull_empty_store`: median 0.015, max 0.018 (n=5)
- `first_build_pre_edit147`: median 0.068, max 0.070 (n=5)
- `noop_pre_edit147`: median 0.018, max 0.021 (n=5)
- `edit_rebuild_line147`: median 0.063, max 0.069 (n=5)

- load1 at run start: min 1.59, median 2.49, max 5.34
- memory free % at run start: min 81, max 84
- runs: 200, non-zero exits: 0
- binary_runs values: {'yes': 161, '-': 39}
