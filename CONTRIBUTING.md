# Contributing to VEIN

Thank you for helping. VEIN replays compiler output instead of running the compiler, so a single wrong replay is worse than any slowdown. The rules below keep it sound.

## Agree on the change first

For anything beyond a small fix, open an issue that describes the problem, the inputs and outputs involved, and how you will verify it, before you open a pull request.

## The soundness rule

A result may be replayed only if every input the compile can observe is part of the cache key or is re-checked before replay, and the replayed outputs are exactly the ones the compile would write.

- If you teach VEIN to cache something new (a flag, an environment variable, a manifest feature, a new kind of output), add every input it introduces to the key or to the recorded reads.
- If you cannot trace an input, make the run a bypass and give the bypass a clear note. Bypassing is always acceptable; replaying stale output never is.
- Every new reuse rule needs a **mutation test**: change the underlying input and show that the next run misses or bypasses instead of replaying.
- Every fix for a false bypass needs a test that the case is now cached *and* a test that the neighbouring unsafe case still bypasses (see `crates/vein-runtime/src/manifest_tests.blood` for the `Link`-block and toolchain-pin cases).

## Crate boundaries

- `crates/vein-core` stays pure: no file system, clock, network or process services. Anything that needs the outside world is an abstract service that `vein-runtime` provides, like `InputOracle`.
- OS-specific behaviour lives in `crates/vein-sys` (and the host-tool discovery in `vein-runtime/src/toolchain.blood`, which mirrors Blood's own).
- `crates/vein-cli` parses arguments and prints reports; the logic belongs in `vein-runtime`.
- `patches/vein-driver.patch` must apply cleanly to the Blood tag in `package.lock` (`v0.0.19`). If you change it, rebuild the driver with `scripts/sync-driver.sh` and run the tests against it.

## Style

- **No code comments.** The code carries its meaning in names, types and tests, as the rest of the tree does. Explain *why* in the commit message and, for design decisions, in `docs/ARCHITECTURE.md`.
- Commit messages follow the existing history: `fix(vein-runtime): …`, `feat(vein-cli): …`, `perf(…)`, `docs: …`, with a body that explains the problem and the reasoning.
- One logical change per commit, and every commit builds and passes its own tests.

## No local paths or private data

Source, tests, fixtures, docs and CI must not contain absolute home paths, user names, host names, tokens or names of private projects. CI rejects tracked files that contain home-directory paths. To block private words too, list them one per line in a git-ignored `.leak-words` file locally. CI reads the same list, separated by newlines or `|`, from the `LEAK_WORDS` repository secret and prints only the names of matching files:

```sh
git grep -n -i -F -f .leak-words -- . ':!.leak-words' && echo "private words found"
```

## Development setup

Install Blood 0.0.22 and an LLVM toolchain (Clang 16+ and LLD on Linux, the Xcode Command Line Tools on macOS, or MSVC + LLVM/LLD on Windows):

```sh
curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh
sh install.sh --version 0.0.22
export PATH="$HOME/.blood/bin:$PATH"
blood pkg fetch
```

On Linux, Blood links its test and dev binaries with LLD when it finds it; with only GNU `ld`, some tests fail to link (`TLS definition … mismatches non-TLS reference`). Install `lld` (for example `apt install lld-19`).

## Verify before opening a pull request

```sh
blood check                              # types and ownership
blood test                               # unit and integration tests
blood build --release vein_cli.main -o vein && ./vein --version
python3 docs/media/render.py --check     # if you touched docs/benchmarks or docs/media
```

On Windows, run the test suite from Git Bash at the workspace root with Python 3, pointing `VEIN_TEST_SHELL` at Git Bash's `sh.exe` and building the `vein-fixture.exe` helper first:

```sh
export VEIN_TEST_SHELL="$(cygpath -w /usr/bin/sh.exe)"
blood build vein_fixture.main -o vein-fixture.exe
python .github/scripts/blood_test.py --timeout=60
```

Most integration tests run the real `blood` from your `PATH` through a wrapper, or a small fake compiler script, against temporary workspaces and stores; they do not touch your `~/.cache/vein`.

### Known host-dependent tests

These tests depend on the host and fail on some Linux VMs without indicating a bug:

| Test | Why it can fail |
| :--- | :--- |
| `vein_sys private directory refuses a directory owned by someone else` | Uses `/root` as a directory owned by another user with mode 0700; some images make `/root` 0755 |
| `vein_runtime directory stamps reach above the root only when it has no workspace.blood` | Expects a directory's timestamps to change when a file is created and removed within milliseconds; Linux's coarse timestamps can hide that |
| `vein_runtime a file that passes through the workspace root during the compile stores nothing` | Same timestamp granularity |

If one of these fails for you, mention it in the pull request; any other failure blocks the merge.

## Benchmarks

Claims about speed, memory or disk use must come with the exact commands, the toolchain versions, the OS and file system, the hardware and the raw per-run data, and must report slow cases as prominently as fast ones. `docs/BENCHMARKS.md` is the template. The README charts are generated from the CSV in `docs/benchmarks/` by `docs/media/render.py`; regenerate them rather than editing SVGs by hand.

## AI-assisted contributions

If a pull request contains code written with an AI assistant, say so in the description. You remain responsible for every line: read it, test it, and be ready to explain it.

## Code of conduct

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
