#!/usr/bin/env python3
"""Check that relative links, images and #anchors in tracked Markdown files resolve."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip())
INLINE = re.compile(r"!?\[(?:[^\[\]]|\[[^\]]*\])*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
REFERENCE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*<?(\S+?)>?(?:\s+\"[^\"]*\")?\s*$")
HTML = re.compile(r"""\b(?:href|src|srcset)\s*=\s*["']([^"']+)["']""")
EXTERNAL = ("http://", "https://", "mailto:")


def tracked_markdown():
    out = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [ROOT / line for line in out.splitlines() if line]


def prose_lines(text):
    fenced = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            yield number, line


def slug(heading):
    heading = re.sub(r"`([^`]*)`", r"\1", heading)
    heading = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    heading = re.sub(r"<[^>]+>", "", heading).replace("*", "").strip().lower()
    heading = re.sub(r"[^\w\- ]", "", heading)
    return heading.replace(" ", "-")


def anchors(path, cache={}):
    if path not in cache:
        found, seen = set(), {}
        for _, line in prose_lines(path.read_text(encoding="utf-8")):
            match = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
            if not match:
                continue
            base = slug(match.group(2))
            count = seen.get(base, 0)
            seen[base] = count + 1
            found.add(base if count == 0 else f"{base}-{count}")
        cache[path] = found
    return cache[path]


def targets(line):
    for pattern in (INLINE, REFERENCE):
        for match in pattern.finditer(line):
            yield match.group(1)
    for match in HTML.finditer(line):
        for part in match.group(1).split(","):
            yield part.strip().split(" ")[0]


def main():
    problems = []
    for page in tracked_markdown():
        for number, line in prose_lines(page.read_text(encoding="utf-8")):
            for target in targets(line):
                if not target or target.startswith(EXTERNAL):
                    continue
                path_part, _, anchor = target.partition("#")
                resolved = page if not path_part else (page.parent / path_part).resolve()
                where = f"{page.relative_to(ROOT)}:{number}"
                if not resolved.exists():
                    problems.append(f"{where}: missing target {target}")
                    continue
                if anchor and resolved.suffix == ".md" and anchor not in anchors(resolved):
                    problems.append(f"{where}: missing anchor #{anchor} in {resolved.relative_to(ROOT)}")
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"checked {len(tracked_markdown())} Markdown files: {len(problems)} broken links")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
