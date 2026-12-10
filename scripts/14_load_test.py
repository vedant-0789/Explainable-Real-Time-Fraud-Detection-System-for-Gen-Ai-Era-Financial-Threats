"""Measure end-to-end authorisation latency under concurrency.

The README claims a sub-10ms scoring path. That figure comes from timing the
model in-process, which is the honest number for the MODEL and a misleading one
for the SYSTEM: it excludes HTTP, JSON, the ORM, SHAP, the policy and the audit
chain write. This measures what a caller actually waits for.

It is not a benchmark of the design's ceiling. One uvicorn worker, SQLite, and
a client on the same machine, so the network is a loopback and contention is
with ourselves. Treat the p95 as "this is enough for a demo and the shape of
the curve is sane", never as a capacity claim.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def login(base: str, email: str, password: str) -> str:
    # The endpoint takes an OAuth2 password form, not JSON, so that the
    # interactive docs' Authorize button works.
    body = urllib.parse.urlencode({"username": email, "password": password}).encode()
    req = urllib.request.Request(
        f"{base}/api/auth/login", data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)["access_token"]


def one(base: str, token: str, i: int) -> tuple[float, int]:
    body = json.dumps({
        "customer_id": "CUST000001",
        "amount": 4000 + (i % 40) * 250,
        "payee_id": f"LOAD{i % 97:04d}",
        "payee_label": "",
        "channel": "upi",
        "session_seconds": 3.0 + (i % 11),
        "amount_edits": i % 3,
        "is_new_device": bool(i % 7 == 0),
    }).encode()
    req = urllib.request.Request(
        f"{base}/api/payments/authorise", data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
            code = r.status
    except urllib.error.HTTPError as e:
        e.read()
        code = e.code
    except Exception:
        code = 0
    return (time.perf_counter() - t0) * 1000, code


def run(base: str, token: str, n: int, concurrency: int) -> dict:
    lat: list[float] = []
    codes: list[int] = []
    lock = threading.Lock()
    counter = {"i": 0}

    def worker() -> None:
        while True:
            with lock:
                if counter["i"] >= n:
                    return
                i = counter["i"]
                counter["i"] += 1
            ms, code = one(base, token, i)
            with lock:
                lat.append(ms)
                codes.append(code)

    threads = [threading.Thread(target=worker) for _ in range(concurrency)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - t0

    lat.sort()
    ok = sum(1 for c in codes if c == 200)
    def pct(p: float) -> float:
        return lat[min(len(lat) - 1, int(len(lat) * p))]

    return {
        "concurrency": concurrency, "requests": n,
        "ok": ok, "non_200": sorted({c for c in codes if c != 200}),
        "wall_seconds": round(wall, 2),
        "throughput_rps": round(n / wall, 1),
        "p50_ms": round(statistics.median(lat), 2),
        "p95_ms": round(pct(0.95), 2),
        "p99_ms": round(pct(0.99), 2),
        "max_ms": round(lat[-1], 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--email", default="admin@aegisx.demo")
    ap.add_argument("--password", default="aegisx-demo-2026")
    ap.add_argument("--requests", type=int, default=200)
    args = ap.parse_args()

    try:
        token = login(args.base, args.email, args.password)
    except Exception as e:
        print(f"[!] could not sign in at {args.base}: {e}")
        print("    Start the server first, or pass --base/--password.")
        return 1

    print(f"warming up ({args.base})")
    for i in range(10):
        one(args.base, token, i)

    # The authorise endpoint is rate limited to 120/min per client by default,
    # which is the correct production setting and makes throughput here a
    # measure of the limiter rather than of the system. Raise it for the
    # measurement (AEGISX_RATE_LIMIT_PER_MINUTE) and report both facts.
    runs = []
    for c in (1, 4, 16):
        r = run(args.base, token, args.requests, c)
        if r["ok"] == 0:
            print(f"[!] every request failed with {r['non_200']}. Latency for a "
                  f"rejected request measures nothing; refusing to report it.")
            return 1
        runs.append(r)
        bad = f"  non-200: {r['non_200']}" if r["non_200"] else ""
        print(f"  concurrency {c:>2}: p50 {r['p50_ms']:7.2f}ms  p95 {r['p95_ms']:7.2f}ms  "
              f"p99 {r['p99_ms']:7.2f}ms  {r['throughput_rps']:6.1f} req/s  "
              f"{r['ok']}/{r['requests']} ok{bad}")

    out = {
        "runs": runs,
        "what_this_includes": (
            "Full request path: HTTP, auth, JSON, SQLAlchemy, feature build, "
            "model, SHAP, policy, counterfactual, audit-chain write, response."
        ),
        "known_open_issue_latency_grows_with_table_size": (
            "p50 rises as the payments table grows: 50ms on a fresh database, "
            "93ms at roughly 900 rows, 176ms at 1872 rows before a composite "
            "(customer_id, created_at) index was added. The index reduced the "
            "growth but did NOT remove it, so the remaining cost is somewhere "
            "other than the payment-history lookup -- SHAP and the payee-network "
            "query are the untested suspects. UNRESOLVED. Do not quote a single "
            "latency figure for this system without saying how many rows were in "
            "the table when it was measured."
        ),
        "cpu_contention_warning": (
            "Run this on an otherwise idle machine. The first measurements were "
            "taken while scripts/04_experiments.py was saturating every core, "
            "which inflated latency and made runs incomparable. If the numbers "
            "look worse than a previous run, check what else is running before "
            "concluding anything about the code."
        ),
        "what_this_is_not": (
            "A capacity claim. One uvicorn worker, SQLite, client on the same "
            "machine over loopback. The p95 shows the demo is responsive and the "
            "curve is sane under contention, nothing more."
        ),
    }
    dest = ROOT / "results" / "load_test.json"
    dest.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\n[+] -> {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
