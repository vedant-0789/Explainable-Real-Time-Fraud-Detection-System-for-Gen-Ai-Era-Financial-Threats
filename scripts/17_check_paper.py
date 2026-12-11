"""Pre-flight the LaTeX source without a LaTeX toolchain.

There is no pdflatex on the development machine, so the usual safety net --
compile it and read the log -- is unavailable. This script checks the classes
of error that a compile would have caught and that are easy to introduce when
editing a paper by hand:

  * \\includegraphics targets that do not exist on disk
  * \\input targets that do not exist
  * \\ref / \\eqref to a label that is never defined
  * \\label defined twice (LaTeX takes the last and warns)
  * macros used but never \\newcommand'd (undefined control sequence)
  * unbalanced \\begin/\\end environments
  * figures and tables that are never referenced in the text

It does NOT replace compiling. It cannot see a TikZ syntax error, a missing
package, or a float that will not place. Compile before submitting.

Usage:  python scripts/17_check_paper.py
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
MAIN = PAPER / "main.tex"


def strip_comments(text: str) -> str:
    # A % preceded by a backslash is a literal percent, not a comment.
    return "\n".join(re.sub(r"(?<!\\)%.*$", "", l) for l in text.splitlines())


def main() -> int:
    if not MAIN.is_file():
        print(f"[FAIL] {MAIN} not found")
        return 1

    raw = MAIN.read_text(encoding="utf-8")
    src = strip_comments(raw)

    # Pull in \input'd files so labels defined in generated tables count.
    inputs = re.findall(r"\\input\{([^}]+)\}", src)
    combined = src
    missing_inputs: list[str] = []
    for rel in inputs:
        cand = PAPER / (rel if rel.endswith(".tex") else rel + ".tex")
        if cand.is_file():
            combined += "\n" + strip_comments(cand.read_text(encoding="utf-8"))
        else:
            missing_inputs.append(rel)

    fails: list[str] = []
    warns: list[str] = []

    # --- \input targets -------------------------------------------------
    # A missing \input guarded by \IfFileExists is intentional, not an error.
    guarded = set(re.findall(r"\\IfFileExists\{([^}]+)\}", src))
    for rel in missing_inputs:
        base = rel if rel.endswith(".tex") else rel + ".tex"
        if base in guarded or rel in guarded:
            warns.append(f"\\input{{{rel}}} missing but guarded by \\IfFileExists")
        else:
            fails.append(f"\\input{{{rel}}} does not exist")

    # --- \includegraphics ----------------------------------------------
    gp = re.search(r"\\graphicspath\{\{([^}]+)\}\}", src)
    searchdirs = [PAPER / gp.group(1)] if gp else []
    searchdirs.append(PAPER)
    figs = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", src)
    for f in figs:
        cands = []
        for d in searchdirs:
            cands.append(d / f)
            if "." not in Path(f).name:
                cands += [d / (f + ext) for ext in (".pdf", ".png", ".jpg", ".eps")]
        if not any(c.is_file() for c in cands):
            fails.append(f"\\includegraphics{{{f}}}: no such file in "
                         + ", ".join(str(d.relative_to(ROOT)) for d in searchdirs))
    print(f"[i] {len(figs)} \\includegraphics, {len(inputs)} \\input")

    # --- labels and refs -------------------------------------------------
    labels = re.findall(r"\\label\{([^}]+)\}", combined)
    dupes = [l for l, n in Counter(labels).items() if n > 1]
    for d in dupes:
        fails.append(f"label defined {Counter(labels)[d]} times: {d}")
    refs = set(re.findall(r"\\(?:eq)?ref\{([^}]+)\}", combined))
    for r in sorted(refs - set(labels)):
        fails.append(f"\\ref{{{r}}} has no matching \\label")
    print(f"[i] {len(set(labels))} labels, {len(refs)} referenced")

    # --- unreferenced floats --------------------------------------------
    for l in sorted(set(labels)):
        if l.startswith(("fig:", "tab:", "alg:")) and l not in refs:
            warns.append(f"float never referenced in the text: {l}")

    # --- macros ----------------------------------------------------------
    defined = set(re.findall(r"\\newcommand\{\\([A-Za-z][A-Za-z0-9]*)\}", combined))
    used = set(re.findall(r"\\([A-Z][A-Za-z0-9]*)\{\}", src))
    for m in sorted(used - defined):
        fails.append(f"\\{m}{{}} used but never defined -- undefined control sequence")
    print(f"[i] {len(defined)} macros defined, {len(used)} used")

    # --- environment balance ---------------------------------------------
    begins = Counter(re.findall(r"\\begin\{([^}]+)\}", src))
    ends = Counter(re.findall(r"\\end\{([^}]+)\}", src))
    for env in set(begins) | set(ends):
        if begins[env] != ends[env]:
            fails.append(f"environment {env!r}: {begins[env]} \\begin vs {ends[env]} \\end")

    # --- a placeholder left in the author block --------------------------
    placeholders = [t for t in ("author@example.edu", "Author Name",
                                "Guide Name", "Co-author Name", "guide@vit.edu",
                                "coauthor@vit.edu") if t in src]
    if placeholders:
        warns.append("author block still contains placeholders: "
                     + ", ".join(placeholders))

    print()
    for w in warns:
        print(f"[warn] {w}")
    for f in fails:
        print(f"[FAIL] {f}")
    if fails:
        print(f"\n[-] {len(fails)} problem(s). Fix before compiling.")
        return 1
    print("\n[+] paper pre-flight clean "
          "(this is NOT a compile -- run pdflatex before submitting)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
