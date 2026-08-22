"""Load profile (DoD `load`): 50 rps sustained, p95 < 250ms on archive reads,
p95 < 400ms on writes. Runs the real ASGI app under uvicorn (workers=1, the
launch topology) and drives it over real HTTP."""

from __future__ import annotations

import asyncio
import os
import statistics
import subprocess
import sys
import time

sys.path.insert(0, ".")
import httpx
from fastapi.testclient import TestClient

import tests.conftest as ct
from continuity.api.app import app
from continuity.providers import registry

DURATION = int(os.environ.get("LOAD_DURATION_S", "30"))
RPS = int(os.environ.get("LOAD_RPS", "50"))
PORT = 8777


async def worker(client: httpx.AsyncClient, path: str, method: str,
                 payload: dict | None, cookie: str | None,
                 latencies: list[float], stop_at: float, interval: float,
                 stagger: float = 0.0) -> None:
    # Stagger start: real traffic is not phase-locked into 1Hz bursts.
    await asyncio.sleep(stagger)
    while time.monotonic() < stop_at:
        t0 = time.monotonic()
        try:
            if method == "GET":
                r = await client.get(path, cookies={"continuity_session": cookie}
                                     if cookie else None)
            else:
                r = await client.post(path, json=payload)
            if r.status_code < 500:
                latencies.append(time.monotonic() - t0)
        except Exception:
            pass
        elapsed = time.monotonic() - t0
        await asyncio.sleep(max(0, interval - elapsed))


async def run_load(cookie: str) -> tuple[list[float], list[float]]:
    reads: list[float] = []
    writes: list[float] = []
    stop_at = time.monotonic() + DURATION
    read_workers = int(RPS * 0.8)
    write_workers = RPS - read_workers
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{PORT}",
                                 timeout=10) as client:
        tasks = (
            [worker(client, "/api/family/stories", "GET", None, cookie,
                    reads, stop_at, 1.0, i / RPS) for i in range(read_workers)]
            + [worker(client, "/api/public/funnel", "POST",
                      {"type": "page_view", "visitor_id": "load", "path": "/"},
                      None, writes, stop_at, 1.0, (read_workers + i) / RPS)
               for i in range(write_workers)]
        )
        await asyncio.gather(*tasks)
    return reads, writes


def p95(xs: list[float]) -> float:
    return statistics.quantiles(xs, n=20)[18] if len(xs) >= 20 else max(xs or [9e9])


def main() -> None:
    # Seed one published family through the product, capture its cookie.
    registry.reset()
    tc = TestClient(app)
    _fam, _ = ct.buy_and_intake(tc, registry.payments(), email="load@example.com",
                               name="Load Family", parent_name="Load Parent")
    cookie = tc.cookies.get("continuity_session")

    env = {**os.environ, "CONTINUITY_RATE_LIMIT_PER_MINUTE": "100000"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "continuity.api.app:app",
         "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"],
        env=env)
    try:
        for _ in range(50):
            try:
                httpx.get(f"http://127.0.0.1:{PORT}/healthz", timeout=1)
                break
            except Exception:
                time.sleep(0.2)
        reads, writes = asyncio.run(run_load(cookie))
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    total = len(reads) + len(writes)
    achieved = total / DURATION
    rp, wp = p95(reads) * 1000, p95(writes) * 1000
    print(f"load: {total} reqs in {DURATION}s (~{achieved:.0f} rps achieved) | "
          f"read p95 {rp:.0f}ms (limit 250) | write p95 {wp:.0f}ms (limit 400)")
    assert achieved >= RPS * 0.8, f"throughput collapsed: {achieved:.0f} rps"
    assert rp < 250, f"read p95 {rp:.0f}ms breaches 250ms"
    assert wp < 400, f"write p95 {wp:.0f}ms breaches 400ms"
    print("LOAD PROFILE PASS")


if __name__ == "__main__":
    main()
