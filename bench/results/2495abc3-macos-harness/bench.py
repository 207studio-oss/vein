#!/usr/bin/env python3
"""VEIN vs stock blood benchmark harness (macOS run of the 3-OS benchmark).

Every timed command is one CSV row. Nothing is dropped. Phases:
  solo      scenarios 1-5 (first build, no-change rebuild, fresh-worktree build,
            check in the built worktree, fresh-worktree check, 1-line edit rebuild)
  parallel  scenario 6 (4 fresh worktrees building at once)
  remote    scenario 7 (vein serve on 127.0.0.1, push then pull on an empty store)
"""

import csv
import datetime
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HOME = Path.home()
REPO = Path("/Users/lume/agent/repos/vein")
COMMIT = "2495abc39dd0c8b0d7042817324e4b27a729693d"
BENCH = HOME / "bench"
WT = BENCH / "wt"
RUNLOGS = BENCH / "runlogs"
VEIN = BENCH / "bin" / "vein"
BLOOD_BIN_DIR = HOME / ".blood" / "bin"
BLOOD_CACHE = HOME / ".cache" / "blood"
VEIN_HOME = HOME / ".cache" / "vein"
PKGS_PRISTINE = BENCH / "pkgs-pristine"
SERVE_ROOT = BENCH / "serve"
CSV_PATH = BENCH / "results" / "raw.csv"
TMPDIR = os.environ.get("TMPDIR", "/tmp")

BUILD = ["build", "--release", "vein_cli.main", "-o", "vein"]
CHECK = ["check"]
OUTPUT = "vein"

EDIT_FILE = "crates/vein-cli/src/cli.blood"
EDIT_OLD = "  du                       store disk usage\n"
EDIT_NEW = "  du                       store disk usage (bench edit)\n"

SETTLE_S = 5.0
S6_JOBS = "6"
CONFIGS = ["S", "V", "S6"]
REMOTE_BIND = "127.0.0.1:7878"
REMOTE_URL = "http://" + REMOTE_BIND

FIELDS = [
    "phase", "scenario", "config", "round", "order", "seconds", "exit",
    "disposition", "vein_log", "source_state", "sha256", "binary_runs",
    "bg_tail_s", "bg_procs", "user_s", "sys_s", "maxrss_mb", "load1",
    "mem_free_pct", "started_at", "worktree", "command",
]

VEIN_LINE = re.compile(r"^vein: (\S+)( forked)? total=.*$", re.M)


def base_env():
    env = {
        "HOME": str(HOME),
        "USER": os.environ.get("USER", "lume"),
        "LOGNAME": os.environ.get("LOGNAME", "lume"),
        "SHELL": "/bin/zsh",
        "PATH": f"{BLOOD_BIN_DIR}:/usr/bin:/bin:/usr/sbin:/sbin",
        "TMPDIR": TMPDIR,
        "LANG": "en_US.UTF-8",
    }
    return env


def vein_env(**extra):
    env = base_env()
    env["VEIN_LOG"] = "1"
    env.update(extra)
    return env


def sh(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


def load1():
    out = sh(["sysctl", "-n", "vm.loadavg"])
    return float(out.strip().strip("{}").split()[0])


def mem_free_pct():
    out = sh(["memory_pressure", "-Q"])
    m = re.search(r"free percentage: (\d+)%", out)
    return int(m.group(1)) if m else -1


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def lingering(exclude=()):
    out = subprocess.run(["ps", "-axo", "pid=,comm="], capture_output=True, text=True).stdout
    procs = []
    for line in out.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        pid, comm = int(parts[0]), parts[1]
        name = os.path.basename(comm)
        if pid in exclude or pid == os.getpid():
            continue
        if name in ("blood", "vein", "blood-dev", "clang", "ld", "ld64"):
            procs.append(f"{name}:{pid}")
    return procs


def pending_tickets():
    tmp = VEIN_HOME / "tmp"
    try:
        names = [n for n in os.listdir(tmp) if n.startswith(".vein-publish.")]
    except FileNotFoundError:
        return []
    return [n for n in names if (tmp / n / "ticket").exists()]


def wait_background(exclude=(), limit_s=300):
    t0 = time.perf_counter()
    seen = set()
    while True:
        tickets = pending_tickets()
        procs = lingering(exclude)
        if tickets:
            seen.add("publish-ticket")
        if not procs and not tickets and not pending_tickets():
            elapsed = time.perf_counter() - t0
            try:
                if any(n.startswith(".vein-publish.") for n in os.listdir(VEIN_HOME / "tmp")):
                    seen.add("leftover-lock-dir")
            except FileNotFoundError:
                pass
            return elapsed, sorted(seen)
        seen.update(p.split(":")[0] for p in procs)
        if time.perf_counter() - t0 > limit_s:
            return time.perf_counter() - t0, sorted(seen | {"TIMEOUT"})
        time.sleep(0.02)


def write_row(row):
    new = not CSV_PATH.exists()
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CSV_PATH, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in FIELDS})


def remove_worktrees():
    if WT.exists():
        for child in WT.iterdir():
            subprocess.run(["git", "-C", str(REPO), "worktree", "remove", "--force", str(child)],
                           capture_output=True)
            shutil.rmtree(child, ignore_errors=True)
    subprocess.run(["git", "-C", str(REPO), "worktree", "prune"], check=True)
    WT.mkdir(parents=True, exist_ok=True)


def reset_caches(exclude=()):
    if lingering(exclude):
        wait_background(exclude)
    shutil.rmtree(BLOOD_CACHE, ignore_errors=True)
    shutil.rmtree(VEIN_HOME, ignore_errors=True)
    (BLOOD_CACHE / "v1").mkdir(parents=True)
    subprocess.run(["cp", "-Rp", str(PKGS_PRISTINE), str(BLOOD_CACHE / "v1" / "pkgs")], check=True)
    os.chmod(BLOOD_CACHE, 0o700)
    os.chmod(BLOOD_CACHE / "v1", 0o700)


def reset_all():
    remove_worktrees()
    reset_caches()
    subprocess.run(["sync"], check=True)


def make_worktree(name):
    path = WT / name
    subprocess.run(["git", "-C", str(REPO), "worktree", "add", "--detach", str(path), COMMIT],
                   check=True, capture_output=True)
    head = sh(["git", "-C", str(path), "rev-parse", "HEAD"]).strip()
    assert head == COMMIT, head
    status = sh(["git", "-C", str(path), "status", "--porcelain"]).strip()
    assert status == "", status
    return path


EDIT147_OLD = '"usage: vein daemon <start|stop|status> (see vein --help)"'
EDIT147_NEW = '"usage: vein daemon start|stop|status (see vein --help)"'


def apply_edit(path, old=EDIT_OLD, new=EDIT_NEW):
    f = path / EDIT_FILE
    text = f.read_text()
    assert text.count(old) == 1
    f.write_text(text.replace(old, new))
    diff = sh(["git", "-C", str(path), "diff", "--numstat"]).strip()
    assert diff == f"1\t1\t{EDIT_FILE}", diff


def command_for(config, args):
    if config == "S":
        return [str(BLOOD_BIN_DIR / "blood"), *args], base_env()
    if config == "S6":
        env = base_env()
        env["BLOOD_JOBS"] = S6_JOBS
        return [str(BLOOD_BIN_DIR / "blood"), *args], env
    return [str(VEIN), "blood", *args], None


def label(config, args):
    prefix = {"S": "blood", "S6": f"BLOOD_JOBS={S6_JOBS} blood", "V": "vein blood"}[config]
    return " ".join([prefix, *args])


def check_binary(path):
    out_path = path / OUTPUT
    if not out_path.exists():
        return "missing"
    r = subprocess.run([str(out_path), "--version"], capture_output=True, text=True)
    return "yes" if r.returncode == 0 and r.stdout.strip() == "vein 0.2.1" else f"no({r.returncode})"


def log_name(phase, scenario, config, rnd, suffix=""):
    return RUNLOGS / f"{phase}-r{rnd}-{config}-{scenario}{suffix}"


def finish_row(row, path, produces, source_state, exclude=()):
    tail, procs = wait_background(exclude)
    row["bg_tail_s"] = f"{tail:.3f}"
    row["bg_procs"] = " ".join(procs)
    if produces and row["exit"] == 0:
        row["sha256"] = sha256(path / OUTPUT)
        row["binary_runs"] = check_binary(path)
    else:
        row["sha256"] = "-"
        row["binary_runs"] = "-"
    row["source_state"] = source_state
    write_row(row)
    print(f"  {row['scenario']:<24} {row['config']} r{row['round']} {float(row['seconds']):9.3f}s "
          f"exit={row['exit']} {row['disposition']:<10} tail={row['bg_tail_s']}s "
          f"sha={row['sha256'][:16]} load1={row['load1']}", flush=True)
    return row


def timed(phase, scenario, config, rnd, order, path, args, env=None, produces=True,
          source_state="base", exclude=()):
    cmd, default_env = command_for(config, args)
    env = env or default_env or vein_env()
    time.sleep(SETTLE_S)
    log = log_name(phase, scenario, config, rnd)
    row = {
        "phase": phase, "scenario": scenario, "config": config, "round": rnd, "order": order,
        "load1": f"{load1():.2f}", "mem_free_pct": mem_free_pct(),
        "started_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "worktree": path.name, "command": label(config, args),
    }
    with open(f"{log}.out", "wb") as out, open(f"{log}.err", "wb") as err:
        t0 = time.perf_counter()
        p = subprocess.Popen(cmd, cwd=path, env=env, stdout=out, stderr=err, stdin=subprocess.DEVNULL)
        _, status, ru = os.wait4(p.pid, 0)
        elapsed = time.perf_counter() - t0
    p.returncode = os.waitstatus_to_exitcode(status)
    stderr = Path(f"{log}.err").read_text(errors="replace")
    m = VEIN_LINE.search(stderr)
    row.update({
        "seconds": f"{elapsed:.3f}", "exit": p.returncode,
        "disposition": (m.group(1) + (" forked" if m.group(2) else "")) if m else ("-" if config != "V" else "none"),
        "vein_log": m.group(0) if m else "",
        "user_s": f"{ru.ru_utime:.3f}", "sys_s": f"{ru.ru_stime:.3f}",
        "maxrss_mb": f"{ru.ru_maxrss / 1048576:.1f}",
    })
    return finish_row(row, path, produces, source_state, exclude)


def solo_round(rnd, config, order):
    print(f"[solo] round {rnd} config {config}", flush=True)
    reset_all()
    a = make_worktree("A")
    timed("solo", "first_build", config, rnd, order, a, BUILD)
    timed("solo", "noop_rebuild", config, rnd, order, a, BUILD)
    b = make_worktree("B")
    timed("solo", "fresh_wt_build", config, rnd, order, b, BUILD)
    timed("solo", "check_built_wt", config, rnd, order, a, CHECK, produces=False)
    c = make_worktree("C")
    timed("solo", "fresh_wt_check", config, rnd, order, c, CHECK, produces=False)
    apply_edit(a)
    timed("solo", "edit_rebuild", config, rnd, order, a, BUILD, source_state="edit")


def edit147_round(rnd, config, order):
    print(f"[edit147] round {rnd} config {config}", flush=True)
    reset_all()
    a = make_worktree("A")
    timed("edit147", "first_build_pre_edit147", config, rnd, order, a, BUILD)
    timed("edit147", "noop_pre_edit147", config, rnd, order, a, BUILD)
    apply_edit(a, EDIT147_OLD, EDIT147_NEW)
    timed("edit147", "edit_rebuild_line147", config, rnd, order, a, BUILD, source_state="edit147")


def parallel_round(rnd, config, order):
    print(f"[parallel] round {rnd} config {config}", flush=True)
    reset_all()
    paths = [make_worktree(f"P{i}") for i in range(1, 5)]
    time.sleep(SETTLE_S)
    l1, mem = f"{load1():.2f}", mem_free_pct()
    started = datetime.datetime.now().isoformat(timespec="seconds")
    procs = {}
    files = []
    t0 = time.perf_counter()
    for i, path in enumerate(paths, 1):
        cmd, env = command_for(config, BUILD)
        env = env or vein_env()
        log = log_name("parallel", f"parallel4_job{i}", config, rnd)
        out, err = open(f"{log}.out", "wb"), open(f"{log}.err", "wb")
        files += [out, err]
        p = subprocess.Popen(cmd, cwd=path, env=env, stdout=out, stderr=err, stdin=subprocess.DEVNULL)
        procs[p.pid] = (i, path, p, log, time.perf_counter())
    ends = {}
    while len(ends) < len(procs):
        pid, status, ru = os.wait4(-1, 0)
        if pid in procs:
            ends[pid] = (time.perf_counter(), status, ru)
    wall = max(e[0] for e in ends.values()) - t0
    for f in files:
        f.close()
    tail, seen = wait_background()
    for pid, (i, path, p, log, start) in sorted(procs.items(), key=lambda kv: kv[1][0]):
        end, status, ru = ends[pid]
        code = os.waitstatus_to_exitcode(status)
        p.returncode = code
        stderr = Path(f"{log}.err").read_text(errors="replace")
        m = VEIN_LINE.search(stderr)
        row = {
            "phase": "parallel", "scenario": f"parallel4_job{i}", "config": config, "round": rnd,
            "order": order, "seconds": f"{end - t0:.3f}", "exit": code,
            "disposition": (m.group(1) + (" forked" if m.group(2) else "")) if m else ("-" if config != "V" else "none"),
            "vein_log": m.group(0) if m else "", "source_state": "base",
            "sha256": sha256(path / OUTPUT) if code == 0 else "-",
            "binary_runs": check_binary(path) if code == 0 else "-",
            "bg_tail_s": f"{tail:.3f}", "bg_procs": " ".join(seen),
            "user_s": f"{ru.ru_utime:.3f}", "sys_s": f"{ru.ru_stime:.3f}",
            "maxrss_mb": f"{ru.ru_maxrss / 1048576:.1f}", "load1": l1, "mem_free_pct": mem,
            "started_at": started, "worktree": path.name,
            "command": label(config, BUILD),
        }
        write_row(row)
        print(f"  parallel4_job{i} {config} r{rnd} {end - t0:9.3f}s exit={code} {row['disposition']} sha={row['sha256'][:16]}", flush=True)
    write_row({
        "phase": "parallel", "scenario": "parallel4_wall", "config": config, "round": rnd, "order": order,
        "seconds": f"{wall:.3f}", "exit": max(os.waitstatus_to_exitcode(e[1]) for e in ends.values()),
        "disposition": "-", "source_state": "base", "sha256": "-", "binary_runs": "-",
        "bg_tail_s": f"{tail:.3f}", "bg_procs": " ".join(seen), "load1": l1, "mem_free_pct": mem,
        "started_at": started, "worktree": "P1-P4",
        "command": "4 x " + label(config, BUILD),
    })
    print(f"  parallel4_wall {config} r{rnd} {wall:9.3f}s tail={tail:.3f}s", flush=True)


def start_server(rnd):
    d = SERVE_ROOT / f"r{rnd}"
    shutil.rmtree(d, ignore_errors=True)
    d.parent.mkdir(parents=True, exist_ok=True)
    env = base_env()
    log = open(RUNLOGS / f"remote-r{rnd}-serve.log", "wb")
    p = subprocess.Popen([str(VEIN), "serve", "--bind", REMOTE_BIND, "--dir", str(d)],
                         env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL)
    for _ in range(200):
        try:
            with urllib.request.urlopen(REMOTE_URL + "/v1/health", timeout=1) as r:
                if r.status == 200:
                    return p, log, d
        except Exception:
            time.sleep(0.05)
    raise RuntimeError("vein serve did not become healthy")


def stop_server(p, log):
    p.send_signal(signal.SIGINT)
    try:
        p.wait(timeout=30)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
    log.close()


def remote_vein(rnd, order):
    print(f"[remote] round {rnd} config V", flush=True)
    reset_all()
    server, log, d = start_server(rnd)
    try:
        r1 = make_worktree("R1")
        timed("remote", "remote_push_first", "V", rnd, order, r1, BUILD,
              env=vein_env(VEIN_REMOTE_URL=REMOTE_URL, VEIN_REMOTE_WRITE="1"), exclude=(server.pid,))
        size = sh(["du", "-sk", str(d)]).split()[0]
        print(f"  server dir after push: {size} KiB", flush=True)
        remove_worktrees()
        reset_caches(exclude=(server.pid,))
        subprocess.run(["sync"], check=True)
        r2 = make_worktree("R2")
        timed("remote", "remote_pull_empty_store", "V", rnd, order, r2, BUILD,
              env=vein_env(VEIN_REMOTE_URL=REMOTE_URL), exclude=(server.pid,))
    finally:
        stop_server(server, log)


def remote_stock(rnd, config, order):
    print(f"[remote] round {rnd} config {config}", flush=True)
    reset_all()
    r3 = make_worktree("R3")
    timed("remote", "remote_stock_first", config, rnd, order, r3, BUILD)


def orders(rnd):
    k = (rnd - 1) % len(CONFIGS)
    return CONFIGS[k:] + CONFIGS[:k]


def main():
    phase = sys.argv[1]
    rounds = [int(x) for x in sys.argv[2].split(",")]
    RUNLOGS.mkdir(parents=True, exist_ok=True)
    for rnd in rounds:
        for order, config in enumerate(orders(rnd), 1):
            if phase == "solo":
                solo_round(rnd, config, order)
            elif phase == "parallel":
                parallel_round(rnd, config, order)
            elif phase == "edit147":
                edit147_round(rnd, config, order)
            elif phase == "remote":
                remote_vein(rnd, order) if config == "V" else remote_stock(rnd, config, order)
            else:
                raise SystemExit(f"unknown phase {phase}")
    remove_worktrees()


if __name__ == "__main__":
    main()
