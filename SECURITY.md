# Security Policy

VEIN replays stored compiler output into your workspace. Its security property is that a replayed result is exactly what the compiler would have produced for the same inputs. Anything that breaks that property is a vulnerability.

## Supported versions

VEIN is pre-1.0 and tracks Blood 0.0.19. Only the latest commit on `main` is supported; fixes are not backported.

## Reporting a vulnerability

Do not open a public issue, pull request or discussion for a security problem.

Report it privately through GitHub's private vulnerability reporting on this repository: **[Report a vulnerability](https://github.com/207studio-oss/vein/security/advisories/new)**. If that form is not available, contact the maintainers of the `207studio-oss` organization privately and ask for a secure channel, without including details in the first message.

Please include:

1. The affected component (`vein-core`, `vein-sys`, `vein-runtime`, `vein-cli`, `patches/vein-driver.patch` or `scripts/sync-driver.sh`) and the commit.
2. Host OS, architecture, file system, and the `vein doctor` output (it masks tokens).
3. A minimal reproduction: the workspace layout, the commands, and the output of the run with `VEIN_LOG=1`.

We aim to acknowledge reports within 72 hours and to agree on a fix and a disclosure date with you before anything is made public.

## In scope

- **Stale or wrong replays**: a hit, coalesced run or remote hit whose outputs, stdout, stderr or exit code differ from what the compiler would produce now. This includes inputs that are read but not keyed (files, environment variables, toolchain files, manifest features) and a bypass condition that should apply but does not.
- **Store and transfer integrity**: an object accepted without matching its BLAKE3 digest, a generation replayed without passing validation, or a way to make `vein serve` store an object that fails its checks.
- **Writes outside the workspace**: a replay or a compile that writes anywhere other than the build's planned outputs, through path traversal, symlinks or output redirection.
- **Remote and server access control**: reading from or writing to `vein serve` without the right token, token disclosure (in logs, `vein doctor`, error messages or plain-HTTP requests VEIN should have refused), and the non-loopback-without-token refusal.
- **Private directories**: the library bundle or staging directories accepted when they are not owner-only.
- **Information leaks**: local paths, host names or environment values written into shared store objects or remote uploads beyond what a generation needs to be replayed.

## Trust model and known limits

- **The local store is trusted.** Anyone who can write to `$VEIN_HOME` can make your builds replay outputs of their choosing. Keep it in your home directory (the default `~/.cache/vein`) and do not share it with other users.
- **Remote writers are trusted.** Downloads are verified against their digests and validated like local results, but a digest proves integrity, not provenance: anyone who can upload to a remote can publish outputs for the keys they upload. Give write access (`VEIN_SERVE_WRITE_TOKEN`, or the only token when there is no separate write token, or write access to a `file://` directory) to trusted builders such as CI, and use read-only tokens elsewhere.
- **`vein serve` has no TLS.** Run it on loopback or behind a TLS-terminating proxy. Clients refuse non-loopback plain HTTP unless `VEIN_REMOTE_ALLOW_INSECURE_HTTP=1`, and send a token over it only with `VEIN_REMOTE_ALLOW_INSECURE_TOKEN=1`.
- **`--token` is visible to other local users** in the process list; prefer `VEIN_SERVE_TOKEN`.
- **The compiler is trusted.** VEIN hashes the compiler and its toolchain to key results, but does not sandbox it. A compile that reads files VEIN does not trace is outside VEIN's guarantees; please report any such case in Blood 0.0.19 that VEIN does not bypass.
- **Blood is pre-alpha.** Blood's own security notes apply to the compiler and to `vein-blood-driver`, which is built from Blood's source with `patches/vein-driver.patch`.
