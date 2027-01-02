#!/usr/bin/env python3
"""Summarize raw.csv into the per-scenario tables of the report. Reads only the CSV."""

import csv
import statistics
import sys
from collections import Counter, defaultdict

CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else "results/raw.csv"
rows = [r for r in csv.DictReader(open(CSV_PATH)) if r.get("included_in_summary", "yes") == "yes"]

groups = defaultdict(list)
for r in rows:
    groups[(r["scenario"], r["config"])].append(r)


def stats(scenario, config):
    rs = groups.get((scenario, config), [])
    xs = [float(r["seconds"]) for r in rs]
    if not xs:
        return None
    return {
        "n": len(xs), "median": statistics.median(xs), "min": min(xs), "max": max(xs),
        "exits": Counter(r["exit"] for r in rs),
        "disp": Counter(r["disposition"] for r in rs),
        "shas": Counter(r["sha256"] for r in rs),
        "runs": [(int(r["round"]), float(r["seconds"])) for r in rs],
        "rows": rs,
    }


def stock_refs():
    refs = defaultdict(set)
    for r in rows:
        if r["config"] in ("S", "S6") and r["sha256"] not in ("", "-") and r["exit"] == "0":
            refs[r["source_state"]].add(r["sha256"])
    return refs


REFS = stock_refs()


def identical(st):
    if st is None:
        return "-"
    with_art = [r for r in st["rows"] if r["sha256"] not in ("", "-")]
    if not with_art:
        return "no artifact"
    same = sum(1 for r in with_art if len(REFS[r["source_state"]]) == 1 and r["sha256"] in REFS[r["source_state"]])
    return f"{same}/{len(with_art)}"


def fmt(st):
    if st is None:
        return "-"
    return f"{st['median']:.3f} ({st['min']:.3f}–{st['max']:.3f})"


def disp(st):
    if st is None:
        return "-"
    parts = [f"{k} ×{v}" for k, v in sorted(st["disp"].items()) if k not in ("-", "")]
    return ", ".join(parts) if parts else "-"


def ratio(stock, vein):
    if stock is None or vein is None:
        return "-", "-"
    s, v = stock["median"], vein["median"]
    return f"{s / v:.2f}", f"{(v / s - 1) * 100:+.1f}%"


HEADLINE = [
    ("1. First build (empty caches, fresh worktree)", "first_build", "first_build"),
    ("2. 1-line edit rebuild, same worktree", "edit_rebuild", "edit_rebuild"),
    ("3. No-change rebuild, same worktree", "noop_rebuild", "noop_rebuild"),
    ("4. Fresh worktree release build (VEIN store filled by worktree A)", "fresh_wt_build", "fresh_wt_build"),
    ("5. Fresh worktree `blood check` (VEIN store filled by worktree A)", "fresh_wt_check", "fresh_wt_check"),
    ("6. 4 fresh worktrees building at once, wall time (empty caches)", "parallel4_wall", "parallel4_wall"),
    ("7. Remote pull over loopback, empty local store vs stock first build", "remote_stock_first", "remote_pull_empty_store"),
]

print("## Headline table\n")
print("| Scenario | n | Stock `blood` median (min–max) s | VEIN median (min–max) s | stock ÷ VEIN | VEIN vs stock | VEIN disposition | VEIN output = stock (SHA-256) | Stock + `BLOOD_JOBS=6` median (min–max) s |")
print("| :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- | ---: |")
def parallel_jobs(config):
    rs = [r for r in rows if r["config"] == config and r["scenario"].startswith("parallel4_job")]
    return {"rows": rs, "disp": Counter(r["disposition"] for r in rs)}


for title, s_scen, v_scen in HEADLINE:
    s, v, s6 = stats(s_scen, "S"), stats(v_scen, "V"), stats(s_scen, "S6")
    if s is None and v is None:
        continue
    r, pct = ratio(s, v)
    n = f"{s['n'] if s else '-'}/{v['n'] if v else '-'}"
    d, ident = disp(v), identical(v)
    if v_scen == "parallel4_wall":
        jobs = parallel_jobs("V")
        d, ident = disp(jobs) + " (12 jobs)", identical(jobs)
    print(f"| {title} | {n} | {fmt(s)} | {fmt(v)} | {r} | {pct} | {d} | {ident} | {fmt(s6)} |")

print("\n## Supplementary comparisons\n")
print("| Comparison | n | Stock median (min–max) s | VEIN median (min–max) s | stock ÷ VEIN | VEIN vs stock | VEIN disposition |")
print("| :--- | ---: | ---: | ---: | ---: | ---: | :--- |")
for title, s_scen, s_cfg, v_scen in [
    ("First build vs stock with `BLOOD_JOBS=6` (same job count VEIN passes)", "first_build", "S6", "first_build"),
    ("1-line edit vs stock with `BLOOD_JOBS=6`", "edit_rebuild", "S6", "edit_rebuild"),
    ("`blood check` in the already-built worktree (fills VEIN store for scenario 5)", "check_built_wt", "S", "check_built_wt"),
    ("Remote push: first build with `VEIN_REMOTE_WRITE=1` vs stock first build (same rounds)", "remote_stock_first", "S", "remote_push_first"),
    ("Remote pull vs stock with `BLOOD_JOBS=6` first build (same rounds)", "remote_stock_first", "S6", "remote_pull_empty_store"),
    ("Remote pull vs stock fresh-worktree build with warm Blood cache (scenario 4 stock, other rounds)", "fresh_wt_build", "S", "remote_pull_empty_store"),
    ("Remote pull vs local fresh-worktree hit (scenario 4 VEIN, other rounds)", None, None, None),
    ("Supplementary set: 1-line edit from the Linux run (`cli.blood` line 147), first build → no-change → edit", "edit_rebuild_line147", "S", "edit_rebuild_line147"),
    ("Supplementary set: same edit vs stock with `BLOOD_JOBS=6`", "edit_rebuild_line147", "S6", "edit_rebuild_line147"),
    ("Supplementary set: its first build", "first_build_pre_edit147", "S", "first_build_pre_edit147"),
    ("Supplementary set: its first build vs stock with `BLOOD_JOBS=6`", "first_build_pre_edit147", "S6", "first_build_pre_edit147"),
    ("Supplementary set: its no-change rebuild", "noop_pre_edit147", "S", "noop_pre_edit147"),
]:
    if s_scen is None:
        a, b = stats("fresh_wt_build", "V"), stats("remote_pull_empty_store", "V")
        print(f"| {title} | {b['n']}/{a['n']} | local hit {fmt(a)} | remote hit {fmt(b)} | {a['median'] / b['median']:.3f} | {(b['median'] / a['median'] - 1) * 100:+.1f}% | remote-hit vs hit |")
        continue
    s, v = stats(s_scen, s_cfg), stats(v_scen, "V")
    r, pct = ratio(s, v)
    print(f"| {title} | {s['n']}/{v['n']} | {fmt(s)} | {fmt(v)} | {r} | {pct} | {disp(v)} |")

print("\n## Every scenario and configuration\n")
print("| Scenario | Config | n | Median s | Min s | Max s | max/min | Exit codes | Disposition | SHA-256 (first 16) | = stock |")
print("| :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- | :--- | :--- |")
order = []
for r in rows:
    key = (r["scenario"], r["config"])
    if key not in order:
        order.append(key)
scen_order = []
for s_, _ in order:
    if s_ not in scen_order:
        scen_order.append(s_)
for scen in scen_order:
    for cfg in ("S", "S6", "V"):
        st = stats(scen, cfg)
        if st is None:
            continue
        shas = ", ".join(f"`{k[:16]}`×{v}" if k not in ("-", "") else "-" for k, v in st["shas"].items())
        exits = ", ".join(f"{k}×{v}" for k, v in st["exits"].items())
        spread = st["max"] / st["min"] if st["min"] > 0 else float("nan")
        print(f"| `{scen}` | {cfg} | {st['n']} | {st['median']:.3f} | {st['min']:.3f} | {st['max']:.3f} | {spread:.2f} | {exits} | {disp(st)} | {shas} | {identical(st) if cfg == 'V' else '-'} |")

print("\n## All runs (seconds, in round order)\n")
print("| Scenario | Config | Runs |")
print("| :--- | :---: | :--- |")
for scen in scen_order:
    for cfg in ("S", "S6", "V"):
        st = stats(scen, cfg)
        if st is None:
            continue
        runs = ", ".join(f"r{rn}: {sec:.3f}" for rn, sec in sorted(st["runs"]))
        print(f"| `{scen}` | {cfg} | {runs} |")

print("\n## Stock reference hashes\n")
for state, hs in sorted(REFS.items()):
    print(f"- {state}: " + ", ".join(f"`{h}`" for h in sorted(hs)))

print("\n## Publish tail after VEIN runs (s)\n")
tails = defaultdict(list)
for r in rows:
    if r["config"] == "V" and r["bg_tail_s"]:
        tails[r["scenario"]].append(float(r["bg_tail_s"]))
for scen, xs in tails.items():
    print(f"- `{scen}`: median {statistics.median(xs):.3f}, max {max(xs):.3f} (n={len(xs)})")

loads = [float(r["load1"]) for r in rows if r["load1"]]
mems = [int(r["mem_free_pct"]) for r in rows if r["mem_free_pct"] not in ("", "-1")]
print(f"\n- load1 at run start: min {min(loads):.2f}, median {statistics.median(loads):.2f}, max {max(loads):.2f}")
print(f"- memory free % at run start: min {min(mems)}, max {max(mems)}")
print(f"- runs: {len(rows)}, non-zero exits: {sum(1 for r in rows if r['exit'] != '0')}")
print(f"- binary_runs values: {dict(Counter(r['binary_runs'] for r in rows))}")
