#!/usr/bin/env python3
"""Stock `blood` vs `vein blood` benchmark harness (one OS, one commit).

Usage: bench.py pilot|full

Every measured command is appended to the CSV as soon as it finishes, and its
command line, working directory, exit code, stdout and stderr are written to
logs/<csv-stem>/<scenario>-<config>-r<round>.log.
"""
import csv
import datetime
import hashlib
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request

COMMIT = "2495abc39dd0c8b0d7042817324e4b27a729693d"
REPO = "/agent/repos/vein"
BASE = "/opt/vein-bench"
HOME = os.path.expanduser("~")
BLOOD = f"{HOME}/.blood/bin/blood"
VEIN = f"{BASE}/bin/vein"
BLOOD_CACHE = f"{HOME}/.cache/blood"
VEIN_HOME = f"{HOME}/.cache/vein"
WT_ROOT = f"{BASE}/wt"
REMOTE_ROOT = f"{BASE}/remote"
PORT = 7878

BUILD = ["build", "--release", "vein_cli.main", "-o", "vein"]
CHECK = ["check"]
OUT = "vein"

EDIT_FILE = "crates/vein-cli/src/cli.blood"
EDIT_OLD = '"usage: vein daemon <start|stop|status> (see vein --help)"'
EDIT_NEW = '"usage: vein daemon start|stop|status (see vein --help)"'

PAUSE_S = 5.0

FIELDS = [
    "scenario", "config", "round", "seconds", "exit", "disposition", "sha256",
    "publish_tail_s", "cpu_user_s", "cpu_sys_s", "steal_pct", "pre_busy_pct", "load1",
    "mem_avail_mib", "balloon_mib", "started_utc", "cwd", "vein_log", "note",
]

CSV_PATH = ""
LOG_DIR = ""


def base_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("VEIN_", "BLOOD_"))}
    env["PATH"] = f"{HOME}/.blood/bin:" + env.get("PATH", "/usr/bin:/bin")
    env["VEIN_LOG"] = "1"
    return env


def command(cfg, args):
    if cfg == "stock":
        return [BLOOD, *args]
    if cfg == "vein":
        return [VEIN, "blood", *args]
    raise ValueError(cfg)


def meminfo():
    d = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, v = line.split(":")
            d[k] = int(v.split()[0])
    return d


def balloon_mib():
    d = {}
    with open("/proc/vmstat") as f:
        for line in f:
            k, v = line.split()
            d[k] = int(v)
    pages = d.get("balloon_inflate", 0) - d.get("balloon_deflate", 0)
    return pages * 4096 // (1024 * 1024)


def cpu_jiffies():
    with open("/proc/stat") as f:
        parts = f.readline().split()[1:]
    vals = [int(x) for x in parts]
    return vals[7], sum(vals)


def cpu_idle_total():
    with open("/proc/stat") as f:
        vals = [int(x) for x in f.readline().split()[1:]]
    return vals[3] + vals[4], sum(vals)


def pause():
    """Sleep PAUSE_S and return the CPU busy percentage over that window."""
    i0, t0 = cpu_idle_total()
    time.sleep(PAUSE_S)
    i1, t1 = cpu_idle_total()
    return f"{100.0 * (1 - (i1 - i0) / max(1, t1 - t0)):.1f}"


def load1():
    with open("/proc/loadavg") as f:
        return float(f.read().split()[0])


def sha256(path):
    if not os.path.isfile(path):
        return "-"
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def pgrep(pattern):
    out = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True).stdout.split()
    return [p for p in out if int(p) != os.getpid()]


def vein_children():
    return pgrep(r"vein __(publish|snapshot|prewarm)")


def background():
    return vein_children() + pgrep(r"(^|/)blood( |$)")


def wait_publish(timeout=900):
    """Wait for detached work left behind by the measured command (VEIN publish, any blood process)."""
    t0 = time.perf_counter()
    while background():
        if time.perf_counter() - t0 > timeout:
            raise RuntimeError("vein background child did not exit")
        time.sleep(0.005)
    return time.perf_counter() - t0


def assert_idle():
    busy = pgrep(r"(^|/)blood( |$)") + pgrep(r"/bin/vein blood") + vein_children()
    if busy:
        raise RuntimeError(f"compiler processes still running: {busy}")


def rm(path):
    if os.path.islink(path) or os.path.isfile(path):
        os.remove(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)


def wipe_all():
    """Remove every Blood and VEIN cache except fetched package sources (v1/pkgs)."""
    assert_idle()
    if os.path.isdir(BLOOD_CACHE):
        for name in os.listdir(BLOOD_CACHE):
            p = os.path.join(BLOOD_CACHE, name)
            if name == "v1":
                for sub in os.listdir(p):
                    if sub != "pkgs":
                        rm(os.path.join(p, sub))
            else:
                rm(p)
    rm(VEIN_HOME)
    subprocess.run(["sync"], check=True)


def new_worktree(name):
    path = f"{WT_ROOT}/{name}"
    if os.path.exists(path):
        subprocess.run(["git", "-C", REPO, "worktree", "remove", "--force", path], capture_output=True)
        rm(path)
    subprocess.run(["git", "-C", REPO, "worktree", "prune"], check=True)
    subprocess.run(["git", "-C", REPO, "worktree", "add", "--detach", path, COMMIT], check=True, capture_output=True)
    head = subprocess.run(["git", "-C", path, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    if head != COMMIT:
        raise RuntimeError(f"worktree {path} is at {head}")
    return path


def drop_worktree(path):
    subprocess.run(["git", "-C", REPO, "worktree", "remove", "--force", path], capture_output=True)
    rm(path)
    subprocess.run(["git", "-C", REPO, "worktree", "prune"], check=True)


def apply_edit(wt):
    path = os.path.join(wt, EDIT_FILE)
    with open(path) as f:
        text = f.read()
    if text.count(EDIT_OLD) != 1:
        raise RuntimeError("edit anchor not found exactly once")
    with open(path, "w") as f:
        f.write(text.replace(EDIT_OLD, EDIT_NEW))


VEIN_LINE = re.compile(r"^vein: (\S+)(?: forked)?\s+total=.*$", re.M)


def vein_line(stderr):
    m = None
    for m in VEIN_LINE.finditer(stderr):
        pass
    if m is None:
        return "", ""
    disp = m.group(1)
    if m.group(0).startswith(f"vein: {disp} forked"):
        disp += " forked"
    return disp, m.group(0)


def write_row(row):
    new = not os.path.exists(CSV_PATH)
    with open(CSV_PATH, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    print(
        f"{row['started_utc'][:19]} {row['scenario']:<24} {row['config']:<5} r{row['round']} "
        f"{row['seconds']:>9} s exit={row['exit']} {row['disposition'] or '-':<10} "
        f"sha={row['sha256'][:16]} tail={row['publish_tail_s']} load1={row['load1']} "
        f"avail={row['mem_avail_mib']}MiB steal={row['steal_pct']}% prebusy={row['pre_busy_pct']}%",
        flush=True,
    )


def write_log(name, cmd, cwd, env_extra, exit_code, stdout, stderr):
    with open(os.path.join(LOG_DIR, name + ".log"), "w") as f:
        f.write(f"cmd: {' '.join(cmd)}\ncwd: {cwd}\nextra env: {env_extra}\nexit: {exit_code}\n")
        f.write("--- stdout\n" + stdout + "\n--- stderr\n" + stderr + "\n")


def measure(scenario, cfg, rnd, cwd, args, extra_env=None, note=""):
    assert_idle()
    busy = pause()
    env = base_env()
    env.update(extra_env or {})
    cmd = command(cfg, args)
    mem = meminfo()["MemAvailable"] // 1024
    bal = balloon_mib()
    la = load1()
    steal0, tot0 = cpu_jiffies()
    ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    started = now_utc()
    t0 = time.perf_counter()
    p = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    secs = time.perf_counter() - t0
    ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    steal1, tot1 = cpu_jiffies()
    tail = wait_publish()
    disp, line = vein_line(p.stderr) if cfg == "vein" else ("", "")
    out_sha = sha256(os.path.join(cwd, OUT)) if args[0] == "build" else "-"
    write_log(f"{scenario}-{cfg}-r{rnd}", cmd, cwd, extra_env or {}, p.returncode, p.stdout, p.stderr)
    row = {
        "scenario": scenario, "config": cfg, "round": rnd, "seconds": f"{secs:.3f}",
        "exit": p.returncode, "disposition": disp, "sha256": out_sha,
        "publish_tail_s": f"{tail:.3f}", "cpu_user_s": f"{ru1.ru_utime - ru0.ru_utime:.2f}",
        "cpu_sys_s": f"{ru1.ru_stime - ru0.ru_stime:.2f}",
        "steal_pct": f"{100.0 * (steal1 - steal0) / max(1, tot1 - tot0):.2f}", "pre_busy_pct": busy,
        "load1": f"{la:.2f}", "mem_avail_mib": mem, "balloon_mib": bal, "started_utc": started,
        "cwd": cwd, "vein_log": line, "note": note,
    }
    write_row(row)
    return row


def solo_flow(cfg, rnd):
    wipe_all()
    a = new_worktree(f"first-{cfg}-r{rnd}")
    measure("first_build", cfg, rnd, a, BUILD)
    measure("noop_rebuild", cfg, rnd, a, BUILD)
    apply_edit(a)
    measure("edit_1line", cfg, rnd, a, BUILD)
    b = new_worktree(f"freshbuild-{cfg}-r{rnd}")
    measure("fresh_wt_build", cfg, rnd, b, BUILD)
    measure("check_populate", cfg, rnd, b, CHECK, note="populates the fresh_wt_check source; not a headline row")
    c = new_worktree(f"freshcheck-{cfg}-r{rnd}")
    measure("fresh_wt_check", cfg, rnd, c, CHECK)
    for wt in (a, b, c):
        drop_worktree(wt)


def parallel_flow(cfg, rnd, jobs=4):
    wipe_all()
    wts = [new_worktree(f"par-{cfg}-r{rnd}-j{i}") for i in range(1, jobs + 1)]
    assert_idle()
    busy = pause()
    env = base_env()
    cmd = command(cfg, BUILD)
    mem = meminfo()["MemAvailable"] // 1024
    bal = balloon_mib()
    la = load1()
    steal0, tot0 = cpu_jiffies()
    ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    started = now_utc()
    barrier = threading.Barrier(jobs)
    results = [None] * jobs

    def worker(i):
        barrier.wait()
        t0 = time.perf_counter()
        p = subprocess.run(cmd, cwd=wts[i], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
        results[i] = (t0, time.perf_counter(), p)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(jobs)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    steal1, tot1 = cpu_jiffies()
    tail = wait_publish()
    start = min(r[0] for r in results)
    end = max(r[1] for r in results)
    disps = []
    shas = []
    exits = []
    for i, (t0, t1, p) in enumerate(results):
        disp, line = vein_line(p.stderr) if cfg == "vein" else ("", "")
        disps.append(disp)
        s = sha256(os.path.join(wts[i], OUT))
        shas.append(s)
        exits.append(p.returncode)
        write_log(f"parallel4_job{i + 1}-{cfg}-r{rnd}", cmd, wts[i], {}, p.returncode, p.stdout, p.stderr)
        write_row({
            "scenario": f"parallel4_job{i + 1}", "config": cfg, "round": rnd,
            "seconds": f"{t1 - t0:.3f}", "exit": p.returncode, "disposition": disp, "sha256": s,
            "publish_tail_s": "", "cpu_user_s": "", "cpu_sys_s": "", "steal_pct": "", "pre_busy_pct": busy,
            "load1": f"{la:.2f}", "mem_avail_mib": mem, "balloon_mib": bal, "started_utc": started,
            "cwd": wts[i], "vein_log": line, "note": f"start offset {t0 - start:.3f}s",
        })
    write_row({
        "scenario": "parallel4_wall", "config": cfg, "round": rnd, "seconds": f"{end - start:.3f}",
        "exit": max(exits), "disposition": "+".join(d or "-" for d in disps),
        "sha256": shas[0] if len(set(shas)) == 1 else "MIXED:" + ",".join(s[:16] for s in shas),
        "publish_tail_s": f"{tail:.3f}", "cpu_user_s": f"{ru1.ru_utime - ru0.ru_utime:.2f}",
        "cpu_sys_s": f"{ru1.ru_stime - ru0.ru_stime:.2f}",
        "steal_pct": f"{100.0 * (steal1 - steal0) / max(1, tot1 - tot0):.2f}", "pre_busy_pct": busy,
        "load1": f"{la:.2f}", "mem_avail_mib": mem, "balloon_mib": bal, "started_utc": started,
        "cwd": WT_ROOT, "vein_log": "", "note": "wall = last job end - first job start",
    })
    for wt in wts:
        drop_worktree(wt)


def start_server(rnd):
    d = f"{REMOTE_ROOT}/r{rnd}"
    rm(d)
    os.makedirs(d)
    log = open(os.path.join(LOG_DIR, f"serve-r{rnd}.log"), "w")
    env = base_env()
    p = subprocess.Popen([VEIN, "serve", "--bind", f"127.0.0.1:{PORT}", "--dir", d], env=env, stdout=log, stderr=subprocess.STDOUT)
    t0 = time.time()
    while True:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/v1/health", timeout=2) as r:
                if r.status == 200:
                    break
        except Exception:
            pass
        if p.poll() is not None or time.time() - t0 > 20:
            raise RuntimeError("vein serve did not become healthy")
        time.sleep(0.1)
    return p, d


def stop_server(p):
    p.send_signal(signal.SIGTERM)
    try:
        p.wait(timeout=20)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()


def dir_stats(d):
    n = 0
    size = 0
    for root, _, files in os.walk(d):
        for f in files:
            n += 1
            size += os.path.getsize(os.path.join(root, f))
    return n, size


def remote_flow(rnd):
    server, d = start_server(rnd)
    url = f"http://127.0.0.1:{PORT}"
    try:
        wipe_all()
        s = new_worktree(f"remote-seed-r{rnd}")
        measure("remote_push_first_build", "vein", rnd, s, BUILD,
                extra_env={"VEIN_REMOTE_URL": url, "VEIN_REMOTE_WRITE": "1"},
                note="first build (miss) that also uploads to vein serve on loopback")
        n, size = dir_stats(d)
        drop_worktree(s)
        wipe_all()
        t = new_worktree(f"remote-pull-r{rnd}")
        measure("remote_pull", "vein", rnd, t, BUILD, extra_env={"VEIN_REMOTE_URL": url},
                note=f"empty local VEIN store and Blood cache (pkgs kept); server held {n} files, {size} bytes")
        drop_worktree(t)
    finally:
        stop_server(server)


def main():
    global CSV_PATH, LOG_DIR
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "pilot":
        solo_rounds, par_rounds, remote_rounds = [0], [0], [0]
    elif mode == "full":
        solo_rounds, par_rounds, remote_rounds = [1, 2, 3, 4, 5], [1, 2, 3], [1, 2, 3, 4, 5]
    else:
        sys.exit("usage: bench.py pilot|full")
    stem = f"2495abc3-linux-{mode}"
    CSV_PATH = f"{BASE}/results/{stem}.csv"
    LOG_DIR = f"{BASE}/logs/{stem}"
    os.makedirs(os.path.dirname(CSV_PATH), exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    os.makedirs(WT_ROOT, exist_ok=True)
    if os.path.exists(CSV_PATH):
        sys.exit(f"{CSV_PATH} exists; refusing to overwrite")
    print(f"mode={mode} csv={CSV_PATH} start={now_utc()}", flush=True)
    for rnd in solo_rounds:
        order = ["stock", "vein"] if rnd % 2 == 1 or rnd == 0 else ["vein", "stock"]
        for cfg in order:
            solo_flow(cfg, rnd)
    for rnd in par_rounds:
        order = ["stock", "vein"] if rnd % 2 == 1 or rnd == 0 else ["vein", "stock"]
        for cfg in order:
            parallel_flow(cfg, rnd)
    for rnd in remote_rounds:
        remote_flow(rnd)
    print(f"done={now_utc()}", flush=True)


if __name__ == "__main__":
    main()
