#!/usr/bin/env python3
"""Summarize a bench.py CSV: median (min-max) per scenario and config, ratios, dispositions, SHA-256 checks."""
import collections
import csv
import statistics
import sys


def load(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def fmt(x):
    return f"{x:.3f}"


def stats(vals):
    return len(vals), statistics.median(vals), min(vals), max(vals)


def cell(vals):
    if not vals:
        return "n/a"
    n, med, lo, hi = stats(vals)
    return f"{fmt(med)} ({fmt(lo)}–{fmt(hi)})"


def ratio(stock, vein):
    if not stock or not vein:
        return "n/a", "n/a"
    s = statistics.median(stock)
    v = statistics.median(vein)
    pct = (v - s) / s * 100.0
    return f"{s / v:.2f}" if s / v < 100 else f"{s / v:.0f}", f"{pct:+.1f}%"


def main():
    rows = load(sys.argv[1])
    groups = collections.defaultdict(list)
    for r in rows:
        groups[(r["scenario"], r["config"])].append(r)

    def secs(scenario, cfg):
        return [float(r["seconds"]) for r in groups.get((scenario, cfg), [])]

    def disp(scenario, cfg):
        c = collections.Counter(r["disposition"] for r in groups.get((scenario, cfg), []))
        return ", ".join(f"{k} ×{v}" for k, v in sorted(c.items())) if c else "n/a"

    # Reference hashes from stock builds.
    base_stock = {r["sha256"] for r in rows if r["config"] == "stock" and r["scenario"] in ("first_build", "noop_rebuild", "fresh_wt_build") or (r["config"] == "stock" and r["scenario"].startswith("parallel4_job"))}
    edit_stock = {r["sha256"] for r in rows if r["config"] == "stock" and r["scenario"] == "edit_1line"}
    print(f"stock base hashes: {sorted(base_stock)}")
    print(f"stock edited hashes: {sorted(edit_stock)}")
    base_ref = next(iter(base_stock)) if len(base_stock) == 1 else None
    edit_ref = next(iter(edit_stock)) if len(edit_stock) == 1 else None

    def identical(scenario, cfg):
        rs = groups.get((scenario, cfg), [])
        if not rs or rs[0]["sha256"] == "-":
            return "no artifact"
        ref = edit_ref if scenario == "edit_1line" else base_ref
        if ref is None:
            return "stock not deterministic"
        same = sum(1 for r in rs if r["sha256"] == ref)
        return f"yes ({same}/{len(rs)})" if same == len(rs) else f"NO ({same}/{len(rs)})"

    exits = collections.Counter(r["exit"] for r in rows)
    print(f"rows: {len(rows)}; exit codes: {dict(exits)}")
    print()

    headline = [
        ("1", "First build (no cache, no compiler DB, fresh worktree)", "first_build", "first_build"),
        ("2", "Same worktree, 1-line edit rebuild", "edit_1line", "edit_1line"),
        ("3", "Same worktree, no-change rebuild", "noop_rebuild", "noop_rebuild"),
        ("4", "Fresh worktree release build (VEIN store populated by another worktree)", "fresh_wt_build", "fresh_wt_build"),
        ("5", "Fresh worktree `blood check` (VEIN store populated by another worktree)", "fresh_wt_check", "fresh_wt_check"),
        ("6", "4 fresh worktrees building at once, wall time", "parallel4_wall", "parallel4_wall"),
    ]
    print("| # | Scenario | n | Stock median (min–max) s | VEIN median (min–max) s | Stock ÷ VEIN | VEIN vs stock | VEIN dispositions | Byte-identical to stock |")
    print("| :-- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |")
    for num, label, s_sc, v_sc in headline:
        s = secs(s_sc, "stock")
        v = secs(v_sc, "vein")
        rat, pct = ratio(s, v)
        if v_sc == "parallel4_wall":
            jobs = [r for k, rs in groups.items() if k[0].startswith("parallel4_job") and k[1] == "vein" for r in rs]
            c = collections.Counter(r["disposition"] for r in jobs)
            dsp = ", ".join(f"{k} ×{n}" for k, n in sorted(c.items())) + f" ({len(jobs)} jobs)"
            ident_v = sum(1 for r in jobs if r["sha256"] == base_ref)
            ident = f"yes ({ident_v}/{len(jobs)} jobs)" if ident_v == len(jobs) else f"NO ({ident_v}/{len(jobs)})"
        else:
            dsp = disp(v_sc, "vein")
            ident = identical(v_sc, "vein")
        print(f"| {num} | {label} | {len(v)} | {cell(s)} | {cell(v)} | {rat} | {pct} | {dsp} | {ident} |")

    rp = secs("remote_pull", "vein")
    if rp:
        for ref_sc, ref_label in (("first_build", "stock first build"), ("fresh_wt_build", "stock fresh-worktree build")):
            s = secs(ref_sc, "stock")
            rat, pct = ratio(s, rp)
            print(f"| 7 | Remote cache pull over loopback, empty local store, vs {ref_label} (scenario {'1' if ref_sc == 'first_build' else '4'} stock runs) | {len(rp)} | {cell(s)} | {cell(rp)} | {rat} | {pct} | {disp('remote_pull', 'vein')} | {identical('remote_pull', 'vein')} |")
    print()

    print("Paired by round (each round ran stock and VEIN back to back, order alternating)")
    print()
    print("| Scenario | Rounds | Per-round VEIN vs stock: median | min | max | Rounds where VEIN was faster |")
    print("| :--- | ---: | ---: | ---: | ---: | ---: |")
    for sc in ("first_build", "edit_1line", "noop_rebuild", "fresh_wt_build", "check_populate", "fresh_wt_check", "parallel4_wall"):
        s_by = {r["round"]: float(r["seconds"]) for r in groups.get((sc, "stock"), [])}
        v_by = {r["round"]: float(r["seconds"]) for r in groups.get((sc, "vein"), [])}
        common = sorted(set(s_by) & set(v_by))
        if not common:
            continue
        diffs = [(v_by[k] - s_by[k]) / s_by[k] * 100.0 for k in common]
        faster = sum(1 for k in common if v_by[k] < s_by[k])
        print(f"| `{sc}` | {len(common)} | {statistics.median(diffs):+.1f}% | {min(diffs):+.1f}% | {max(diffs):+.1f}% | {faster}/{len(common)} |")
    print()

    print("Auxiliary rows")
    print()
    print("| Scenario | Config | n | Median (min–max) s | Dispositions | Byte-identical to stock |")
    print("| :--- | :--- | ---: | ---: | :--- | :--- |")
    for sc in ("check_populate", "remote_push_first_build"):
        for cfg in ("stock", "vein"):
            v = secs(sc, cfg)
            if v:
                print(f"| `{sc}` | {cfg} | {len(v)} | {cell(v)} | {disp(sc, cfg) if cfg == 'vein' else '—'} | {identical(sc, cfg) if cfg == 'vein' else '—'} |")
    s = secs("first_build", "stock")
    v = secs("remote_push_first_build", "vein")
    if v:
        rat, pct = ratio(s, v)
        print(f"\nremote_push_first_build vs stock first_build: stock÷vein {rat}, vein vs stock {pct}")
    s = secs("check_populate", "stock")
    v = secs("check_populate", "vein")
    if v:
        rat, pct = ratio(s, v)
        print(f"check_populate: stock÷vein {rat}, vein vs stock {pct}")
    print()

    print("Every scenario, every config")
    print()
    print("| Scenario | Config | n | Median | Min | Max | Dispositions | SHA-256 (first 16) | max pre-run CPU busy % | max steal % | load1 range |")
    print("| :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- | ---: | ---: | :--- |")
    order = ["first_build", "noop_rebuild", "edit_1line", "fresh_wt_build", "check_populate", "fresh_wt_check",
             "parallel4_job1", "parallel4_job2", "parallel4_job3", "parallel4_job4", "parallel4_wall",
             "remote_push_first_build", "remote_pull"]
    for sc in order:
        for cfg in ("stock", "vein"):
            rs = groups.get((sc, cfg), [])
            if not rs:
                continue
            vals = [float(r["seconds"]) for r in rs]
            n, med, lo, hi = stats(vals)
            shas = sorted({r["sha256"][:16] if not r["sha256"].startswith("MIXED") else r["sha256"] for r in rs})
            c = collections.Counter(r["disposition"] for r in rs)
            d = ", ".join(f"{k} ×{v}" for k, v in sorted(c.items())) if cfg == "vein" else "—"
            busy = [float(r["pre_busy_pct"]) for r in rs if r.get("pre_busy_pct")]
            steal = [float(r["steal_pct"]) for r in rs if r.get("steal_pct")]
            loads = [float(r["load1"]) for r in rs]
            print(f"| `{sc}` | {cfg} | {n} | {fmt(med)} | {fmt(lo)} | {fmt(hi)} | {d} | {', '.join('`' + s + '`' if s != '-' else '—' for s in shas)} | "
                  f"{max(busy) if busy else float('nan'):.1f} | {max(steal) if steal else 0:.2f} | {min(loads):.2f}–{max(loads):.2f} |")
    print()

    tails = [float(r["publish_tail_s"]) for r in rows if r["publish_tail_s"]]
    print(f"background tail after each run: max {max(tails):.3f} s over {len(tails)} measurements")
    mem = [int(r["mem_avail_mib"]) for r in rows]
    bal = [int(r["balloon_mib"]) for r in rows]
    print(f"MemAvailable at run start: {min(mem)}–{max(mem)} MiB; balloon inflated: {min(bal)}–{max(bal)} MiB")
    cpu = [(r["scenario"], r["config"], float(r["cpu_user_s"]) + float(r["cpu_sys_s"]), float(r["seconds"])) for r in rows if r["cpu_user_s"]]
    agg = collections.defaultdict(list)
    for sc, cfg, c, s in cpu:
        agg[(sc, cfg)].append((c, s))
    print()
    print("| Scenario | Config | median child CPU s (user+sys) | median CPU/wall |")
    print("| :--- | :--- | ---: | ---: |")
    for sc in order:
        for cfg in ("stock", "vein"):
            v = agg.get((sc, cfg))
            if v:
                print(f"| `{sc}` | {cfg} | {statistics.median(c for c, _ in v):.2f} | {statistics.median(c / s for c, s in v):.2f} |")


if __name__ == "__main__":
    main()
