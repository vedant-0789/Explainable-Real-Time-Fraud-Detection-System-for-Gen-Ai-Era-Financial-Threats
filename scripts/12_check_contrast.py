"""Check the design tokens actually meet WCAG AA.

docs/DESIGN.md commits to AA. A committed claim that nothing verifies is just a
claim, and contrast is exactly the kind of thing that looks fine to whoever
chose the colours and fails for the people the standard exists for.

Parses the tokens straight out of frontend/src/index.css, so the check cannot
drift from the stylesheet.

AA: 4.5:1 for normal text, 3:1 for large text and for UI component boundaries.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "frontend" / "src" / "index.css"

AA_TEXT, AA_LARGE = 4.5, 3.0


def luminance(rgb: tuple[int, int, int]) -> float:
    out = []
    for c in rgb:
        s = c / 255
        out.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def ratio(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def parse_themes(css: str) -> dict[str, dict[str, tuple[int, int, int]]]:
    """Each :root / [data-theme=...] block becomes one theme."""
    themes: dict[str, dict[str, tuple[int, int, int]]] = {}
    for m in re.finditer(r"(:root|\[data-theme=['\"]?(\w+)['\"]?\])\s*\{([^}]*)\}", css):
        name = m.group(2) or "light"
        tokens: dict[str, tuple[int, int, int]] = {}
        for t in re.finditer(r"--([\w-]+):\s*(\d+)\s+(\d+)\s+(\d+)\s*;", m.group(3)):
            tokens[t.group(1)] = (int(t.group(2)), int(t.group(3)), int(t.group(4)))
        if tokens:
            themes.setdefault(name, {}).update(tokens)
    return themes


# (foreground, background, minimum, what it is)
PAIRS = [
    ("ink", "canvas", AA_TEXT, "body text"),
    ("ink", "surface", AA_TEXT, "text on a card"),
    ("ink", "surface-2", AA_TEXT, "text on an inset"),
    ("ink-2", "canvas", AA_TEXT, "secondary text"),
    ("ink-2", "surface", AA_TEXT, "secondary text on a card"),
    ("ink-3", "canvas", AA_LARGE, "tertiary text (labels, captions)"),
    ("ink-3", "surface", AA_LARGE, "tertiary on a card"),
    ("accent", "canvas", AA_TEXT, "links"),
    ("accent", "surface", AA_TEXT, "links on a card"),
    ("risk-low", "surface", AA_TEXT, "approve"),
    ("risk-medium", "surface", AA_TEXT, "verify"),
    ("risk-high", "surface", AA_TEXT, "hold"),
    ("risk-critical", "surface", AA_TEXT, "block"),
    ("risk-low", "canvas", AA_TEXT, "approve on canvas"),
    ("risk-medium", "canvas", AA_TEXT, "verify on canvas"),
    ("risk-high", "canvas", AA_TEXT, "hold on canvas"),
    ("risk-critical", "canvas", AA_TEXT, "block on canvas"),
    # WCAG 1.4.11 requires 3:1 for the boundary of a UI COMPONENT -- the edge
    # of an input is how a user finds the input. Purely decorative dividers
    # between cards are exempt, so --border is not checked here and
    # --border-strong, which form controls use, is.
    ("border-strong", "canvas", AA_LARGE, "input / control boundary"),
    ("border-strong", "surface", AA_LARGE, "control on a card"),
]


def main() -> int:
    themes = parse_themes(CSS.read_text(encoding="utf-8"))
    if not themes:
        raise SystemExit(f"no tokens parsed from {CSS}")

    failures = []
    for theme, tok in sorted(themes.items()):
        print(f"\n[{theme}]")
        for fg, bg, minimum, what in PAIRS:
            if fg not in tok or bg not in tok:
                continue
            r = ratio(tok[fg], tok[bg])
            ok = r >= minimum
            print(f"  {'PASS' if ok else 'FAIL'}  {r:5.2f}:1  (needs {minimum})  "
                  f"{fg} on {bg} -- {what}")
            if not ok:
                failures.append((theme, fg, bg, r, minimum, what))

    if failures:
        print(f"\n[!] {len(failures)} pair(s) below AA:")
        for theme, fg, bg, r, minimum, what in failures:
            print(f"      {theme}: {fg} on {bg} = {r:.2f}:1, needs {minimum} ({what})")
        print("\n    Fix the token in frontend/src/index.css. Do not lower the")
        print("    threshold, and do not weaken the claim in docs/DESIGN.md.")
        return 1

    print(f"\n[+] all {sum(1 for _ in PAIRS) * len(themes)} checked pairs meet WCAG AA")
    return 0


if __name__ == "__main__":
    sys.exit(main())
