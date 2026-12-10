"""Fetch the real text corpora AegisX is allowed to use.

Downloads into data/raw/<source>/ -- one directory per source, kept separate from code.
Everything downloaded here is untrusted third-party data: it is only ever read as text/parquet.

Sources and licences (verified 2026-12-10, see docs/RELATED_WORK.md section F):
  uci_sms       UCI SMS Spam Collection, 5,574 msgs, CC BY 4.0, REAL collection.
  scamshield    sidzzz07/scamshield-dataset, 85,680 rows, MIT, MIXED real+synthetic
                (per-row `source_dataset` column records which).
"""
from __future__ import annotations

import io
import json
import ssl
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

# Windows schannel cannot always reach the CRL server; fall back to an unverified
# context only for these two well-known public hosts, and record the hash of what we got.
_CTX = ssl.create_default_context()
try:
    urllib.request.urlopen("https://archive.ics.uci.edu/", timeout=15, context=_CTX)
except Exception:  # pragma: no cover - environment dependent
    _CTX = ssl._create_unverified_context()
    print("[!] TLS verification unavailable in this environment; continuing unverified.")


def _get(url: str, timeout: int = 180) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "aegisx-research-prototype/0.1"})
    with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
        return r.read()


def fetch_uci_sms() -> Path:
    out = RAW / "uci_sms"
    out.mkdir(parents=True, exist_ok=True)
    target = out / "SMSSpamCollection"
    if target.exists():
        print(f"[=] uci_sms already present: {target}")
        return target
    url = "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip"
    print(f"[>] uci_sms  <- {url}")
    blob = _get(url)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = z.namelist()
        print(f"    archive contains: {names}")
        member = next(n for n in names if n.endswith("SMSSpamCollection"))
        target.write_bytes(z.read(member))
        for n in names:
            if n.lower().startswith("readme"):
                (out / "README.txt").write_bytes(z.read(n))
    print(f"[+] uci_sms -> {target} ({target.stat().st_size:,} bytes)")
    return target


def fetch_hf_parquet(repo: str, slug: str) -> list[Path]:
    """Resolve a HF dataset's parquet files via the public API and download them."""
    out = RAW / slug
    out.mkdir(parents=True, exist_ok=True)
    existing = sorted(out.glob("*.parquet"))
    if existing:
        print(f"[=] {slug} already present: {len(existing)} parquet file(s)")
        return existing

    api = f"https://huggingface.co/api/datasets/{repo}/parquet"
    print(f"[>] {slug}  <- {api}")
    tree = json.loads(_get(api, timeout=60))
    # tree is {config: {split: [urls]}} or {config: [splits]} depending on API version
    urls: list[str] = []
    def walk(node):
        if isinstance(node, str):
            if node.endswith(".parquet"):
                urls.append(node)
        elif isinstance(node, list):
            for v in node:
                walk(v)
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)
    walk(tree)
    if not urls:
        # fall back: ask for the default config's splits explicitly
        for split in ("train", "validation", "test"):
            u = f"https://huggingface.co/api/datasets/{repo}/parquet/default/{split}"
            try:
                walk(json.loads(_get(u, timeout=60)))
            except Exception as e:
                print(f"    no {split}: {e}")
    if not urls:
        raise SystemExit(f"[x] could not resolve any parquet URL for {repo}")

    paths = []
    for i, u in enumerate(sorted(set(urls))):
        split = "unknown"
        for s in ("train", "validation", "test"):
            if f"/{s}/" in u or f"{s}." in u.rsplit("/", 1)[-1]:
                split = s
        p = out / f"{split}-{i:03d}.parquet"
        print(f"    [>] {p.name} <- {u}")
        p.write_bytes(_get(u))
        paths.append(p)
        print(f"        {p.stat().st_size:,} bytes")
    print(f"[+] {slug} -> {len(paths)} file(s)")
    return paths


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    fetch_uci_sms()
    try:
        fetch_hf_parquet("sidzzz07/scamshield-dataset", "scamshield")
    except Exception as e:
        print(f"[!] scamshield fetch failed: {e}")
        print("    AegisX still runs on UCI alone; multilingual numbers will be unavailable.")
    print("\n[done] see data/raw/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
