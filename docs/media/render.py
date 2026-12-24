#!/usr/bin/env python3
"""Render the README/docs SVGs. Benchmark figures are computed from the raw CSV.

    python3 docs/media/render.py          # rewrite docs/media/*.svg
    python3 docs/media/render.py --check  # exit 1 if any SVG is out of date
"""

import csv
import math
import statistics
import sys
from html import escape
from pathlib import Path

MEDIA = Path(__file__).resolve().parent
RESULTS = MEDIA.parent / "benchmarks" / "results-2026-12-24.csv"

SANS = "ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"

THEMES = {
    "dark": {
        "bg0": "#0d1117", "bg1": "#1c0d12", "panel": "#161b22", "panel2": "#1f1418",
        "border": "#30363d", "text": "#e6edf3", "muted": "#9198a1", "faint": "#6e7681",
        "grid": "#262c36", "accent": "#ff5c63", "accent2": "#ff9a8d", "stock": "#7d8590",
        "good": "#3fb950", "warn": "#e3b341",
    },
    "light": {
        "bg0": "#ffffff", "bg1": "#fff0ef", "panel": "#f6f8fa", "panel2": "#fff5f4",
        "border": "#d0d7de", "text": "#1f2328", "muted": "#59636e", "faint": "#818b98",
        "grid": "#e6e9ed", "accent": "#d1242f", "accent2": "#e5534b", "stock": "#8c959f",
        "good": "#1a7f37", "warn": "#9a6700",
    },
}


def load_medians():
    groups = {}
    with RESULTS.open(newline="") as handle:
        for row in csv.DictReader(handle):
            groups.setdefault((row["scenario"], row["config"]), []).append(float(row["seconds"]))
    return {key: statistics.median(values) for key, values in groups.items()}


def text(x, y, body, size, fill, weight=400, anchor="start", family=SANS, extra=""):
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-family="{family}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{extra}>{escape(body)}</text>'
    )


def svg(width, height, title, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">\n'
        f"<title>{escape(title)}</title>\n" + "\n".join(body) + "\n</svg>\n"
    )


def backdrop(width, height, t, name):
    return [
        "<defs>",
        f'<linearGradient id="{name}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{t["bg0"]}"/><stop offset="1" stop-color="{t["bg1"]}"/></linearGradient>',
        "</defs>",
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="20" fill="url(#{name})" stroke="{t["border"]}"/>',
    ]


def banner(t):
    width, height = 1280, 340
    body = backdrop(width, height, t, "bannerBg")
    body.append(text(76, 170, "VEIN", 104, t["text"], 800, extra=' letter-spacing="8"'))
    body.append(text(392, 170, "v0.1.0", 24, t["muted"], 600, family=MONO))
    body.append(text(80, 214, "Content-addressed build cache for the Blood compiler", 26, t["text"], 600))
    body.append(text(80, 248, "Cache-hit accelerator for git worktrees, multi-agent builds and Warp Remote CAS.", 18, t["muted"]))
    x = 80
    for chip in ["904.5× fresh-worktree build", "1,240.9× blood check", "byte-identical outputs"]:
        w = len(chip) * 8.4 + 30
        body.append(f'<rect x="{x}" y="270" width="{w:.0f}" height="34" rx="17" fill="{t["panel"]}" stroke="{t["accent"]}" stroke-opacity="0.55"/>')
        body.append(text(x + w / 2, 292, chip, 15, t["text"], 600, "middle"))
        x += w + 12

    hub_x, hub_y = 1060, 170
    tips = [(905, 66), (885, 128), (880, 198), (895, 262), (930, 312)]
    for i, (tx, ty) in enumerate(tips):
        cx1, cx2 = tx + 70, hub_x - 70
        body.append(
            f'<path d="M{tx},{ty} C{cx1},{ty} {cx2},{hub_y + (ty - hub_y) * 0.35:.0f} {hub_x - 24},{hub_y}" '
            f'fill="none" stroke="{t["accent"]}" stroke-width="{2.2 + (i % 3) * 0.9:.1f}" stroke-opacity="{0.45 + 0.1 * (i % 3):.2f}" stroke-linecap="round"/>'
        )
        body.append(f'<circle cx="{tx}" cy="{ty}" r="6" fill="{t["bg0"]}" stroke="{t["accent2"]}" stroke-width="2.5"/>')
    for i, label in enumerate(["worktree", "worktree", "CI runner", "worktree", "agent"]):
        tx, ty = tips[i]
        body.append(text(tx - 12, ty + 4, label, 12, t["faint"], 500, "end", MONO))
    body.append(
        f'<path d="M{hub_x + 24},{hub_y} C{hub_x + 70},{hub_y} {hub_x + 80},{hub_y - 70} {hub_x + 128},{hub_y - 70}" '
        f'fill="none" stroke="{t["accent2"]}" stroke-width="2.4" stroke-dasharray="6 6" stroke-linecap="round"/>'
    )
    body.append(f'<circle cx="{hub_x + 134}" cy="{hub_y - 70}" r="7" fill="{t["bg0"]}" stroke="{t["accent2"]}" stroke-width="2.5"/>')
    body.append(text(hub_x + 134, hub_y - 88, "vein serve", 12, t["faint"], 500, "middle", MONO))
    body.append(f'<circle cx="{hub_x}" cy="{hub_y}" r="34" fill="{t["panel"]}" stroke="{t["accent"]}" stroke-width="3"/>')
    body.append(f'<circle cx="{hub_x}" cy="{hub_y}" r="22" fill="{t["accent"]}" fill-opacity="0.16"/>')
    body.append(text(hub_x, hub_y + 5, "CAS", 15, t["text"], 700, "middle", MONO))
    body.append(text(hub_x, hub_y + 58, "one compile, many replays", 12, t["faint"], 500, "middle", MONO))
    return svg(width, height, "VEIN: a content-addressed build cache for the Blood compiler", body)


def seconds(value):
    if value < 1:
        return f"{value * 1000:.0f} ms"
    return f"{value:.3f} s"


def verdict(stock, vein):
    if vein <= stock:
        return f"{stock / vein:,.1f}× faster", "good"
    return f"+{(vein / stock - 1) * 100:.1f}% slower", "warn"


def benchmarks(t, m):
    reuse = [
        ("Fresh worktree · release build", "local hit: new git worktree after one build", ("fresh_worktree", "S"), ("fresh_worktree", "V")),
        ("Fresh worktree · blood check", "local hit: type and ownership check", ("check_fresh_worktree", "S"), ("check_fresh_worktree", "V")),
        ("Fresh worktree · after a 1-line edit", "local hit: the edit was built in another worktree", ("fresh_worktree_same_edit", "S"), ("fresh_worktree_same_edit", "V")),
        ("Remote cache hit · empty local store (loopback)", "Warp Remote CAS, no compile · vs stock zero-cache cold build", ("cold", "S"), ("remote_pull_empty_store", "V")),
        ("4 agents, same commit, empty store (wall)", "1 compile shared: 3 of 4 coalesced", ("parallel4_wall", "S"), ("parallel4_wall", "V")),
        ("No-op rebuild · same worktree", "local hit: nothing changed", ("noop", "S"), ("noop", "V")),
    ]
    cost = [
        ("True zero-cache cold build", "first miss: hash, stage and publish around the compile", ("cold", "S"), ("cold", "V")),
        ("1-line edit · same worktree", "incremental miss", ("edit_incremental", "S"), ("edit_incremental", "V")),
        ("Zero-cache blood check", "first miss: nothing to reuse yet", ("check_cold", "S"), ("check_cold", "V")),
    ]
    width, row_h, top = 1280, 58, 132
    height = top + (len(reuse) + len(cost)) * row_h + 2 * 40 + 118
    lo, hi = math.log10(0.004), math.log10(400)
    x0, x1 = 520, 1060

    def at(value):
        return x0 + (math.log10(value) - lo) / (hi - lo) * (x1 - x0)

    body = backdrop(width, height, t, "benchBg")
    body.append(text(40, 52, "VEIN v0.1.0 vs stock blood: measured medians", 26, t["text"], 700))
    body.append(text(40, 80, "Real-world 22k-LOC Blood 0.0.19 workspace · wall time, log scale, lower is better · n = 5 (n = 3 for parallel)", 15, t["muted"]))
    for i, (label, fill) in enumerate([("stock blood 0.0.19", t["stock"]), ("vein + vein-blood-driver", t["accent"])]):
        lx = 40 + i * 230
        body.append(f'<rect x="{lx}" y="98" width="14" height="14" rx="3" fill="{fill}"/>')
        body.append(text(lx + 22, 110, label, 14, t["text"], 500))

    rows_end = top + (len(reuse) + len(cost)) * row_h + 2 * 40
    for tick, label in [(0.01, "10 ms"), (0.1, "100 ms"), (1, "1 s"), (10, "10 s"), (100, "100 s")]:
        gx = at(tick)
        body.append(f'<line x1="{gx:.1f}" y1="{top - 6}" x2="{gx:.1f}" y2="{rows_end - 8}" stroke="{t["grid"]}" stroke-width="1"/>')
        body.append(text(gx, rows_end + 12, label, 12, t["faint"], 500, "middle", MONO))

    y = top
    for heading, rows in [("Cache hits: worktrees, agents, Warp Remote CAS (accelerated)", reuse), ("Zero-cache and incremental compiles (not accelerated)", cost)]:
        body.append(text(40, y + 24, heading.upper(), 12, t["faint"], 700, extra=' letter-spacing="1.2"'))
        body.append(f'<line x1="40" y1="{y + 32}" x2="{width - 40}" y2="{y + 32}" stroke="{t["border"]}"/>')
        y += 40
        for label, note, stock_key, vein_key in rows:
            stock, vein = m[stock_key], m[vein_key]
            body.append(text(40, y + 24, label, 16, t["text"], 600))
            body.append(text(40, y + 44, note, 13, t["muted"]))
            for offset, value, fill in [(10, stock, t["stock"]), (30, vein, t["accent"])]:
                bw = max(at(value) - x0, 3)
                body.append(f'<rect x="{x0}" y="{y + offset}" width="{bw:.1f}" height="14" rx="3" fill="{fill}"/>')
                body.append(text(x0 + bw + 8, y + offset + 12, seconds(value), 12, t["muted"], 500, family=MONO))
            claim, tone = verdict(stock, vein)
            body.append(text(width - 40, y + 34, claim, 17, t[tone], 700, "end"))
            y += row_h

    foot = rows_end + 46
    body.append(text(40, foot, "Linux 6.12 x86_64 VM · 8-core Intel Xeon · 15 GiB RAM · Clang/LLD 19.1.7 · 122 .blood files, 21,963 lines, 11.4 MB release binary", 13, t["muted"]))
    body.append(text(40, foot + 22, "178 runs, every exit 0, every release binary byte-identical across configurations (SHA-256) · raw data: docs/benchmarks/results-2026-12-24.csv", 13, t["muted"]))
    return svg(width, height, "VEIN measured benchmark medians against stock blood", body)


def box(x, y, w, h, t, title, lines, tone="panel", stroke=None, dashed=False, mono_lines=False):
    dash = ' stroke-dasharray="7 6"' if dashed else ""
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{t[tone]}" stroke="{stroke or t["border"]}" stroke-width="1.5"{dash}/>']
    out.append(text(x + 18, y + 30, title, 16, t["text"], 700))
    for i, line in enumerate(lines):
        out.append(text(x + 18, y + 54 + i * 20, line, 13, t["muted"], 400, family=MONO if mono_lines else SANS))
    return out


def arrow(x1, y1, x2, y2, t, label=None, color=None, label_dx=0, label_dy=-8):
    color = color or t["faint"]
    out = [f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="2" marker-end="url(#arrowhead)"/>']
    if label:
        out.append(text((x1 + x2) / 2 + label_dx, (y1 + y2) / 2 + label_dy, label, 12, color, 600, "middle", MONO))
    return out


def architecture(t):
    width, height = 1280, 860
    body = backdrop(width, height, t, "archBg")
    body.insert(1, f'<marker id="arrowhead" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{t["faint"]}"/></marker>')
    body.append(text(40, 52, "How one vein blood invocation runs", 26, t["text"], 700))
    body.append(text(40, 80, "Every run is a verified replay, a compile (stored only when provably safe), or a bypass that runs the compiler unchanged.", 15, t["muted"]))

    body += box(40, 110, 300, 92, t, "vein blood <verb> <args>", ["build · check · test · lint are cached", "anything else bypasses"], mono_lines=False)
    body += box(420, 110, 380, 92, t, "classify + soundness checks", ["known flags, outputs inside the workspace,", "no untraced native link inputs or BLOOD_* paths"])
    body += box(880, 110, 360, 92, t, "bypass", ["run the compiler with the same args;", "nothing is stored (VEIN_LOG shows why)"], tone="panel2", stroke=t["faint"], dashed=True)
    body += arrow(340, 156, 418, 156, t)
    body += arrow(800, 156, 878, 156, t, "refused", label_dy=-10)

    body += box(420, 250, 820, 112, t, "cache key (BLAKE3, schema vein-1)", [
        "workspace snapshot: *.blood sources, manifests, package.lock, blood-lint.json; ancestor manifests",
        "toolchain digest: compiler, blood-dev, share/, std-store, clang / ld.lld / mold / cc on the host",
        "BLOOD_* and compiler env, normalized args, target, daemon mode, library bundle state",
    ])
    body += arrow(610, 202, 610, 248, t, "cacheable", label_dx=48, label_dy=4)

    lookups = [
        ("1 · local CAS", ["probe → generations", "validate reads + outputs"], "hit"),
        ("2 · singleflight", ["flight lock per probe;", "wait for the builder"], "coalesced"),
        ("3 · remote CAS", ["GET /v1/{probes,generations,blobs}", "verify every BLAKE3 digest"], "remote-hit"),
    ]
    for i, (title, lines, outcome) in enumerate(lookups):
        bx = 420 + i * 280
        body += box(bx, 410, 260, 100, t, title, lines)
        body.append(f'<rect x="{bx + 150}" y="{422}" width="96" height="22" rx="11" fill="{t["accent"]}" fill-opacity="0.14" stroke="{t["accent"]}" stroke-opacity="0.6"/>')
        body.append(text(bx + 198, 437, outcome, 12, t["accent"], 700, "middle", MONO))
        if i:
            body += arrow(bx - 20, 460, bx - 2, 460, t)
    body += arrow(610, 362, 610, 408, t)

    body += box(420, 560, 820, 112, t, "miss: compile once, then store", [
        "memory/CPU admission lease (RSS history, /proc/meminfo + PSI or sysctl) → compile into private staging",
        "re-check inputs, toolchain and directories after the compile → publish generation, push if VEIN_REMOTE_WRITE=1",
        "failures, disturbed compiles and test runs with unvouched verdicts are never stored",
    ], stroke=t["accent"])
    body += arrow(1170, 510, 1170, 558, t, "absent everywhere", label_dx=-76, label_dy=4)

    body += box(40, 250, 330, 422, t, "replay", [
        "every hit, coalesced or remote-hit:",
        "",
        "· generation decoded and re-hashed",
        "· recorded reads checked against",
        "  the live workspace snapshot",
        "· output contract: exit 0, planned",
        "  output slots only, inside workspace",
        "· blobs staged, re-hashed, then",
        "  installed by atomic rename",
        "· stdout / stderr replayed byte",
        "  for byte",
        "",
        "the store lives in $VEIN_HOME",
        "(default ~/.cache/vein)",
    ])
    body += arrow(418, 460, 372, 460, t)

    crates = [
        ("vein-cli", "commands, doctor, serve, bench, watch"),
        ("vein-runtime", "driver, CAS store, singleflight, leases, remote"),
        ("vein-core", "pure model: digests, codec, keys, validation"),
        ("vein-sys", "files, locks, processes, host memory"),
    ]
    body.append(text(40, 716, "CRATES", 12, t["faint"], 700, extra=' letter-spacing="1.2"'))
    for i, (name, role) in enumerate(crates):
        cx = 40 + i * 302
        body.append(f'<rect x="{cx}" y="728" width="290" height="92" rx="12" fill="{t["panel"]}" stroke="{t["border"]}" stroke-width="1.5"/>')
        body.append(text(cx + 18, 760, name, 16, t["accent"], 700, family=MONO))
        body.append(text(cx + 18, 786, role, 13, t["muted"]))
        if i < 3:
            body.append(text(cx + 296, 778, "→", 16, t["faint"], 700, "middle"))
    return svg(width, height, "VEIN architecture: classify, key, look up, replay or compile once", body)


def outputs():
    medians = load_medians()
    files = {}
    for name, theme in THEMES.items():
        files[f"banner-{name}.svg"] = banner(theme)
        files[f"benchmarks-{name}.svg"] = benchmarks(theme, medians)
        files[f"architecture-{name}.svg"] = architecture(theme)
    return files


def main():
    check = "--check" in sys.argv[1:]
    stale = []
    for name, content in outputs().items():
        path = MEDIA / name
        if check:
            if not path.exists() or path.read_text() != content:
                stale.append(name)
        else:
            path.write_text(content)
    if stale:
        print("out of date: " + ", ".join(stale) + " (run python3 docs/media/render.py)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
