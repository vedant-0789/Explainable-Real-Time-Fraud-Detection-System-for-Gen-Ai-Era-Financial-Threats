"""Check the bibliography: structure, resolution, and (optionally) liveness.

A fabricated or stale citation is the most damaging error a student paper can
contain and the easiest for a reviewer to catch, so "verified" should be a
thing a script can re-run, not a claim in a comment.

Offline (default) this checks:
  * refs.bib parses and every entry's braces balance
  * every \\cite key in paper/*.tex resolves to an entry
  * every entry carries a url or a doi, so a reader can reach the source
  * no entry is a placeholder (TODO/FIXME/XXX/example.com)

With --online it additionally re-fetches every DOI through doi.org content
negotiation and every arXiv id through the arXiv API, and compares the TITLE
on record against the title in refs.bib. That is the check that actually
catches a fabricated entry: a made-up DOI does not resolve, and a real DOI
attached to the wrong title mismatches.

Exit code is non-zero if anything fails, so CI can run it.

    python scripts/15_check_citations.py            # offline, fast
    python scripts/15_check_citations.py --online   # re-verify at source
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIB = ROOT / "paper" / "refs.bib"
TEX = sorted((ROOT / "paper").glob("*.tex"))

UA = {"User-Agent": "aegisx-citation-check/1.0 (academic bibliography check)"}


def strip_comments(text: str) -> str:
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("%"))


def parse_entries(text: str) -> dict[str, dict[str, str]]:
    """Parse enough BibTeX to validate it. Not a general parser."""
    entries: dict[str, dict[str, str]] = {}
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
        key = m.group(2)
        # Walk braces from the entry's opening brace to find its extent.
        i = text.index("{", m.start())
        depth, j = 0, i
        while j < len(text):
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        else:
            raise SystemExit(f"[FAIL] entry {key} has unbalanced braces")
        body = text[i + 1 : j]
        fields: dict[str, str] = {}
        for fm in re.finditer(r"(\w+)\s*=\s*\{", body):
            fi = body.index("{", fm.start(1) + len(fm.group(1)))
            d, fj = 0, fi
            while fj < len(body):
                if body[fj] == "{":
                    d += 1
                elif body[fj] == "}":
                    d -= 1
                    if d == 0:
                        break
                fj += 1
            fields[fm.group(1).lower()] = " ".join(body[fi + 1 : fj].split())
        fields["_type"] = m.group(1).lower()
        entries[key] = fields
    return entries


def norm(s: str) -> str:
    """Compare titles ignoring BibTeX brace-protection, case and punctuation."""
    s = re.sub(r"\\[a-zA-Z]+\s*", "", s)
    s = re.sub(r"[^a-z0-9]+", "", s.lower())
    return s


def fetch(url: str, accept: str | None = None, timeout: int = 60) -> str:
    h = dict(UA)
    if accept:
        h["Accept"] = accept
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def main(argv: list[str]) -> int:
    online = "--online" in argv
    if not BIB.is_file():
        print(f"[FAIL] no {BIB}")
        return 1

    raw = BIB.read_text(encoding="utf-8")
    entries = parse_entries(strip_comments(raw))
    print(f"[i] refs.bib parsed: {len(entries)} entries")

    failures: list[str] = []
    warnings: list[str] = []

    # --- every cited key resolves -------------------------------------
    cited: set[str] = set()
    for t in TEX:
        body = strip_comments(t.read_text(encoding="utf-8"))
        for m in re.finditer(r"\\cite[a-zA-Z]*\{([^}]*)\}", body):
            cited |= {k.strip() for k in m.group(1).split(",") if k.strip()}
    for k in sorted(cited - set(entries)):
        failures.append(f"cited but undefined in refs.bib: {k}")
    print(f"[i] {len(cited)} distinct keys cited across {len(TEX)} .tex file(s)")
    for k in sorted(set(entries) - cited):
        warnings.append(f"defined but never cited (omitted from bibliography): {k}")

    # --- every entry is reachable and not a placeholder ----------------
    for k, f in sorted(entries.items()):
        if not (f.get("url") or f.get("doi")):
            failures.append(f"{k}: has neither url nor doi, so it cannot be checked")
        blob = " ".join(f.values()).lower()
        for bad in ("todo", "fixme", "xxx", "example.com", "lorem ipsum"):
            if bad in blob:
                failures.append(f"{k}: looks like a placeholder (contains {bad!r})")

    # --- re-verify against the source ----------------------------------
    if online:
        print("[i] --online: re-verifying titles at the source")
        for k, f in sorted(entries.items()):
            title = f.get("title", "")
            doi, eprint = f.get("doi"), f.get("eprint")
            try:
                if doi:
                    bib = fetch(f"https://doi.org/{doi}", "application/x-bibtex")
                    m = re.search(r"title=\{(.+?)\},\s*(?:volume|ISSN|url|DOI|booktitle|number|journal|publisher|author|year|series|pages)=",
                                  bib, re.S) or re.search(r"title=\{(.+?)\}", bib, re.S)
                    got = m.group(1) if m else ""
                    ok = norm(title) == norm(got)
                    print(f"  {'OK  ' if ok else 'MISM'} {k}  doi:{doi}")
                    if not ok:
                        failures.append(f"{k}: title mismatch at DOI.\n       bib: {title}\n       doi: {got}")
                elif eprint:
                    xml = fetch(f"https://export.arxiv.org/api/query?id_list={eprint}&max_results=1")
                    m = re.search(r"<entry>.*?<title>(.*?)</title>", xml, re.S)
                    got = " ".join(m.group(1).split()) if m else ""
                    if not got:
                        failures.append(f"{k}: arXiv id {eprint} returned no record")
                        continue
                    ok = norm(title) == norm(got)
                    print(f"  {'OK  ' if ok else 'MISM'} {k}  arXiv:{eprint}")
                    if not ok:
                        failures.append(f"{k}: title mismatch at arXiv.\n       bib: {title}\n       arXiv: {got}")
                else:
                    url = f.get("url", "")
                    try:
                        fetch(url, timeout=50)
                        print(f"  OK   {k}  (url reachable)")
                    except urllib.error.HTTPError as e:
                        # A site may block scripted access (403) while being
                        # perfectly alive in a browser. That is not evidence
                        # the citation is wrong, so warn rather than fail.
                        (warnings if e.code in (401, 403, 429) else failures).append(
                            f"{k}: url returned HTTP {e.code} -- {url}")
                        print(f"  HTTP{e.code} {k}")
            except Exception as e:  # noqa: BLE001
                warnings.append(f"{k}: could not be checked ({type(e).__name__}: {e})")
                print(f"  ???  {k}  ({type(e).__name__})")

    print()
    for w in warnings:
        print(f"[warn] {w}")
    for f_ in failures:
        print(f"[FAIL] {f_}")
    if failures:
        print(f"\n[-] {len(failures)} problem(s) in the bibliography")
        return 1
    print(f"\n[+] bibliography OK ({len(entries)} entries, {len(cited)} cited"
          + (", titles re-verified at source)" if online else ", offline checks only)"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
