"""100 concurrent users against a real loopback HTTP server, isolated SQLite DB."""

import json
import platform
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import httpx
import numpy as np
import uvicorn
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]


def main():
    samples, errors = [], []
    barrier = threading.Barrier(100)
    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(Path(tmp) / "db", lambda: date(2027, 4, 12), rate_limit=20000)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8189, log_level="error", access_log=False))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        if not server.started:
            raise RuntimeError("Nie uruchomiono serwera pomiarowego")

        def user(i):
            with httpx.Client(base_url="http://127.0.0.1:8189", timeout=30) as c:
                s = c.post("/api/sessions", json={}).json()
                c.headers["Authorization"] = "Bearer " + s["token"]
                barrier.wait(timeout=45)
                local = []
                for message in ["Zarezerwuj B202", "Jutro o 10:00 na 60 minut", "Nie"]:
                    start = time.perf_counter()
                    r = c.post(f"/api/sessions/{s['id']}/messages", json={"message": message})
                    local.append((time.perf_counter() - start) * 1000)
                    r.raise_for_status()
                c.delete(f"/api/sessions/{s['id']}")
                return local

        started = time.perf_counter()
        try:
            with ThreadPoolExecutor(max_workers=100) as pool:
                futures = [pool.submit(user, i) for i in range(100)]
                for f in futures:
                    try:
                        samples.extend(f.result())
                    except Exception as exc:
                        errors.append(str(exc))
        finally:
            server.should_exit = True
            thread.join(timeout=10)
    report = {
        "users": 100,
        "requests_measured": len(samples),
        "duration_s": time.perf_counter() - started,
        "p50_ms": float(np.percentile(samples, 50)) if samples else None,
        "p95_ms": float(np.percentile(samples, 95)) if samples else None,
        "errors": errors,
        "platform": platform.platform(),
        "profile": "loopback HTTP, 100 równoległych użytkowników, 3 tury na użytkownika, limiter 20000/min; profil domyślny 120/min",
        "passed": bool(samples) and not errors and float(np.percentile(samples, 95)) <= 2000,
    }
    (ROOT / "reports/performance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
