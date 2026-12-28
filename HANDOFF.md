# Handoff: warm-daemon incremental `--release` edit

Branch: `cursor/warm-daemon-incremental-9877`
Base: `main` at `c2f53860`

Output binaries from the patched driver matched stock Blood 0.0.22 SHA-256 on the measured cases below. The four phase targets are not yet at the requested floors.

## Measured warm 1-line `blood build --release vein_cli.main`

Edit site: `crates/vein-cli/src/bench_stats.blood` empty-count `median`.
`--self-profile` is accepted by the daemon only with `VEIN_DAEMON=shared` and `VEIN_DAEMON_PROFILE=1`. Worktree daemon runs `--self-profile` in process.

| Phase | main `c2f53860` warm edit | this branch warm edit (`median: 20`) |
| --- | ---: | ---: |
| wall | 7218 ms | 6767 ms |
| check | 1651 ms | 1517 ms |
| emit | 1478 ms | 1496 ms |
| scan (inside emit) | 474 ms | 502 ms |
| lib_llvm | 2803 ms | 2664 ms |
| link | 169 ms | 179 ms |
| close | 404 ms | 389 ms |

Stock SHA-256 for that edit: `2f8b00260c9cf702d1acd83c849faf2073c81b57e1f96d970f1688cf0445f204`.
Original program SHA-256: `1c9a241a8cfb1f758173c3c15976016ae6ef1cacdf13b3e3f32f619a99dbb86b`.
Windows IR tree (`--emit=ir --target=x86_64-pc-windows-msvc`) matched stock.

## Completed

- Daemon-resident emit scan hold keyed by path, snapshot, deps digest, unit content, content digest, id, and resolved refs.
- Body-only edits re-key only units whose content digest changed or whose refs touch a dirty unit.
- Close hold keyed by packed `LinkInputs` digest. On a miss, delta close fills unchanged units from the prior in-memory bundle.
- `CLOSE_MEMO_MAX_UNITS` raised so this program can memoize inside one query session.
- Revert to the original source, `BLOOD_DAEMON=0`, and `VEIN_NO_DAEMON=1` reproduced the stock original SHA-256.
- `blood check`, `shellcheck scripts/sync-driver.sh`, and Windows IR emit passed.
- `python3 .github/scripts/blood_test.py`: 392 passed, 2 failed. One is the known host-dependent `/root` mode check (`493 != 448`). The other, `vein_runtime store round trips a blob and reports a corrupted one instead of returning it`, passed on an immediate rerun.

## Left

1. Incremental emit is still about 1.5 s. Scan still clones and merges about 6,919 rows. Cache the merged scan outcome and re-merge only dirty units.
2. Check producer time is already about 3 ms. The remaining check stage is link-plan retries (12 passes, 11 unfinished, about 1.3 s).
3. Close is still about 0.39 s. Filling clean units still clones every `FinalUnit`.
4. One dirty `-O3` LLVM shard is about 2.7 s. Object cache already skips unchanged IR. That shard time is the current byte-identical LLVM floor unless CGU or optimization policy changes, which this task forbids.
5. Full correctness matrix still needed: sequential body edits A/B/C, signature/export edit, compile-error then fix, other-module edit, file add/delete, daemon kill and respawn, interleaved 7-round stock vs main vs this branch.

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

Regenerate the patch from stock `v0.0.22` at `/tmp/blood-src` and the edited tree at `/tmp/blood-work`, with `a/compiler` and `b/compiler` paths.
