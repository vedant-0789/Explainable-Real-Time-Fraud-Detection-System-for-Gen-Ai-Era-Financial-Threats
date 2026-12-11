"""Build a self-contained Overleaf upload from the current results.

The zip is deliberately NOT committed. A build artefact in git goes stale the
moment a result changes, and this project has already been bitten once by a
stale generated file disagreeing with the model that was served. Rebuild it
instead -- it takes under a second.

Runs the pre-flight first and refuses to package a paper that fails it.

Usage:  python scripts/18_overleaf_package.py
Output: paper/aegisx-paper-overleaf.zip
"""
from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
OUT = PAPER / "aegisx-paper-overleaf.zip"


def main() -> int:
    pre = subprocess.run(
        [sys.executable, "-I", str(ROOT / "scripts" / "17_check_paper.py")],
        cwd=ROOT, capture_output=True, text=True,
    )
    sys.stdout.write(pre.stdout)
    if pre.returncode != 0:
        print("[-] pre-flight failed; not packaging a broken paper")
        return 1

    members: list[tuple[Path, str]] = []
    for name in ("main.tex", "refs.bib", "OVERLEAF.md"):
        p = PAPER / name
        if not p.is_file():
            print(f"[FAIL] missing {name}")
            return 1
        members.append((p, name))

    gen = PAPER / "generated"
    tables = sorted(gen.glob("*.tex"))
    figures = sorted((gen / "figures").glob("*.pdf"))
    if not tables:
        print("[FAIL] no generated tables -- run scripts/11_paper_tables.py")
        return 1
    if not figures:
        print("[FAIL] no generated figures -- run scripts/16_figures.py")
        return 1
    members += [(p, f"generated/{p.name}") for p in tables]
    members += [(p, f"generated/figures/{p.name}") for p in figures]

    OUT.unlink(missing_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in members:
            z.write(src, arc)

    kb = OUT.stat().st_size / 1024
    print(f"\n[+] {OUT.relative_to(ROOT)} ({kb:.0f} KB, {len(members)} files)")
    print(f"    {len(tables)} table(s), {len(figures)} figure(s)")
    print("    Upload to Overleaf: New Project -> Upload Project.")
    print("    Compiler pdfLaTeX, bibliography BibTeX.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
