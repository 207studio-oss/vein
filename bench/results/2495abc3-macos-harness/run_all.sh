#!/bin/bash
set -euo pipefail
cd "$HOME/bench"
snap() {
  {
    echo "== $1 $(date '+%Y-%m-%dT%H:%M:%S%z')"
    uptime
    pmset -g therm 2>&1
    memory_pressure -Q 2>&1 | tail -1
  } >> logs/phase-snapshots.log
}
snap start
python3 -u harness/bench.py solo 1,2,3,4,5 2>&1 | tee -a logs/harness-solo.log
snap after-solo
python3 -u harness/bench.py parallel 1,2,3 2>&1 | tee -a logs/harness-parallel.log
snap after-parallel
python3 -u harness/bench.py remote 1,2,3,4,5 2>&1 | tee -a logs/harness-remote.log
snap end
echo "ALL_DONE"
