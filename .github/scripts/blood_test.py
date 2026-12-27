#!/usr/bin/env python3
"""Run `blood test --json` and fail on any failure except the documented host-dependent tests.

CONTRIBUTING.md#known-host-dependent-tests explains why these depend on the host.
"""

import json
import shutil
import subprocess
import sys

HOST_DEPENDENT = {
    "vein_sys.vein_sys private directory refuses a directory owned by someone else",
    "vein_runtime.vein_runtime directory stamps reach above the root only when it has no workspace.blood",
    "vein_runtime.vein_runtime a file that passes through the workspace root during the compile stores nothing",
}


def main():
    launcher = ["vein"] if shutil.which("vein") else []
    run = subprocess.run(
        [
            *launcher,
            "blood",
            "test",
            "--json",
            "--timeout=vein_runtime.vein_runtime driver replays the first run of a worktree hydrated with verdicts=60",
            "--timeout=vein_cli.vein_cli async snapshot does not hold a piped caller=90",
            "--timeout=vein_cli.vein_cli immediate follow-up edit after an async snapshot keeps the store intact=90",
            "--timeout=vein_cli.vein_cli watch pre-warm hits and supersedes a stale edit=90",
            "--timeout=vein_cli.vein_cli linux VEIN_WORKERS keeps stock blood objects and binary byte-identical=90",
            *sys.argv[1:],
            "--timeout=vein_runtime.vein_runtime peak memory is recorded unless a daemon may have compiled=120",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    sys.stderr.write(run.stderr)
    start = run.stdout.find("{")
    try:
        report = json.loads(run.stdout[start:]) if start >= 0 else None
    except json.JSONDecodeError:
        report = None
    if not isinstance(report, dict) or "choices" not in report:
        print(run.stdout)
        print(f"::error::blood test produced no JSON report (exit {run.returncode})")
        return 1

    failed = []
    for choice in report["choices"]:
        observation = choice.get("observation") or {}
        if choice.get("cached") or observation.get("stop") == "Complete":
            continue
        failed.append(choice["name"])
        print(f"FAILED {choice['name']}\n{observation.get('detail', '').rstrip()}")
        for stream in ("stdout", "stderr"):
            captured = (observation.get(stream) or "").strip()
            if captured:
                print(f"--- {stream} (last 4000 bytes)\n{captured[-4000:]}")
        print()

    print(f"picked={report.get('picked')} executed={report.get('executed')} cached={report.get('cached')} passed={report.get('passed')} failed={report.get('failed')} refused={report.get('refused')}")
    allowed = set() if sys.platform == "win32" else HOST_DEPENDENT
    unexpected = [name for name in failed if name not in allowed]
    for name in failed:
        if name in allowed:
            print(f"::warning::host-dependent test failed on this runner: {name}")
    if report.get("refused"):
        print(f"::error::blood test refused {report['refused']} test(s)")
        return 1
    if report.get("failed", 0) != len(failed):
        print(f"::error::blood test reported {report.get('failed')} failures but {len(failed)} were identified")
        return 1
    if not report.get("picked"):
        print("::error::blood test picked no tests")
        return 1
    if unexpected:
        print(f"::error::{len(unexpected)} test(s) failed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
