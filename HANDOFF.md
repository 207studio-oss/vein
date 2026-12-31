# Handoff: warm-daemon incremental `--release` edit

Branch: `cursor/warm-daemon-incremental-9877`
Base: `main` at `c2f53860`

Output binaries from the patched driver matched stock Blood 0.0.22 SHA-256 on the cases below. The four phase targets are not yet at the requested floors.

## Measured warm 1-line `blood build --release vein_cli.main`

Edit site: `crates/vein-cli/src/bench_stats.blood` empty-count `median`.
Daemon: `VEIN_DAEMON=shared`, driver `/tmp/vein-driver-pr/vein-blood-driver`, isolated `HOME=/tmp/home-pr`.
`--self-profile` needs `VEIN_DAEMON_PROFILE=1`. Profile output is on stdout.

Unprofiled warm edits after this change: 6.160 s, 8.987 s, 6.095 s.

| Phase | main `c2f53860` warm edit | previous branch (`43e0573`) | this change, profiled daemon edit (`median: 42`) |
| --- | ---: | ---: | ---: |
| wall | 7218 ms | 6767 ms | 6804 ms |
| check | 1651 ms | 1517 ms | 1107 ms |
| emit | 1478 ms | 1496 ms | 1488 ms |
| scan (inside emit) | 474 ms | 502 ms | 490 ms |
| lib_llvm | 2803 ms | 2664 ms | 2996 ms |
| link | 169 ms | 179 ms | 241 ms |
| close | 404 ms | 389 ms | 386 ms |

Link plan on that edit: 1 pass, 178 ms. Before the signature preload, a warm body edit restarted the link walk once per missing clean `Contract.Signature` (13 passes, about 1.3 s on the release driver).

Stock SHA-256 for `median: 45`: `3c9787a645b6ca98c014ae132b8c44256e6353877bca88ef5c9c97db18ddc76a`.
Original program SHA-256: `1c9a241a8cfb1f758173c3c15976016ae6ef1cacdf13b3e3f32f619a99dbb86b`.
Windows IR tree (`--emit=ir --target=x86_64-pc-windows-msvc`) matched stock.

## Completed

- Warm frontier link now serves clean `Contract.Signature` facets before the first link pass: prior link-plan owners, signature and fields edges, admitted bindings, and `CExport` candidate ids. A body-only edit finishes the link plan in one pass.
- The served signatures are the same clean contract memos the stock walk reads. `median: 45` and the restored original both matched stock SHA-256.
- Daemon-resident emit scan hold and close hold from the previous commit remain in the patch.
- `blood check`, `shellcheck scripts/sync-driver.sh`, and Windows IR emit passed.
- `python3 .github/scripts/blood_test.py` clean rerun: 393 passed, 1 failed. The remaining failure is the host-dependent `/root` mode check (`493 != 448`).

## Left

1. Incremental emit is still about 1.5 s. Scan still clones and merges about 6,922 rows (about 0.49 s). Leaf emission is still about 0.32 s on a 1-unit edit. Target is about 0.05 s.
2. Check is still about 1.1 s. Link is one pass. The remaining check time is frontier pool, accept, replay, and unattributed wave time (about 0.52 s leftover on the profiled edit). Target is about 0.10 s.
3. Close is still about 0.39 s. Storing the close hold still clones the closed bundle. Target is about 0.02 s.
4. One dirty `-O3` LLVM shard is about 3.0 s on the profiled edit. Object cache already skips unchanged IR. That shard time is the current byte-identical LLVM floor unless CGU or optimization policy changes, which this task forbids.
5. Full correctness matrix still needed: sequential body edits A/B/C, signature/export edit, compile-error then fix, other-module edit, file add/delete, `BLOOD_DAEMON=0`, `VEIN_NO_DAEMON=1`, daemon kill and respawn, interleaved 7-round stock vs main vs this branch.

## Resume

```sh
unset BLOOD_CPU BLOOD_QUERY_PROFILE BLOOD_DAEMON VEIN_NO_DAEMON
export HOME=/tmp/home-pr
export PATH="$HOME/.blood/bin:$PATH"
export VEIN_BLOOD_BIN=/tmp/vein-driver-pr/vein-blood-driver
export VEIN_DAEMON=shared
cd /agent/repos/vein
git checkout -- crates/vein-cli/src/bench_stats.blood
/tmp/vein-main blood build --release vein_cli.main -o /tmp/vein-pr-warm
# edit one body line, then:
export VEIN_DAEMON_PROFILE=1
/tmp/vein-main blood build --release vein_cli.main -o /tmp/vein-pr-edit
```

Rebuild the driver from the patched Blood tree:

```sh
unset BLOOD_CPU BLOOD_QUERY_PROFILE
export HOME=/home/ubuntu
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_DAEMON=0
export BLOOD_CPU=x86-64-v3
cd /tmp/blood-work
blood build --release blood.drive.main -o /tmp/vein-driver-pr/vein-blood-driver
unset BLOOD_CPU
/tmp/vein-driver-pr/vein-blood-driver build --std-store /tmp/vein-driver-pr/std-store
```

Regenerate the patch from stock `v0.0.22` at `/tmp/blood-src` and the edited tree at `/tmp/blood-work`, with `a/compiler` and `b/compiler` paths. `/tmp/blood-work` is the tree that matches `patches/vein-driver.patch`.
