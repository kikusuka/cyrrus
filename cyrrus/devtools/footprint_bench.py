"""Footprint benchmark (lightweight track): what does cyrrus actually cost?

Measures, on the machine it runs on:

- **idle RSS** — resident memory of a process that imported cyrrus and is
  serving the gateway (with a fake upstream so no real model is needed)
- **RSS under load** — after N chat requests with facts stored
- **per-request latency** — median/p95 added by the cyrrus pipeline
- **dependency count** — installed requires of the cyrrus dist (core = 0)

Platform RSS: /proc/self/status on Linux, GetProcessMemoryInfo on Windows.
Numbers are relative evidence for the "lightweight" claim — publish them
per release, per the roadmap's footprint track.

    python devtools/footprint_bench.py [--requests 200] [--facts 1000]
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import statistics
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "cyrrus"))


def rss_bytes():
    """Resident set size of this process, or None if unavailable."""
    try:
        with open("/proc/self/status") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    if sys.platform == "win32":
        try:
            class _PMC(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]
            counters = _PMC()
            counters.cb = ctypes.sizeof(_PMC)
            k32 = ctypes.windll.kernel32
            psapi = ctypes.windll.psapi
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            psapi.GetProcessMemoryInfo.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
            psapi.GetProcessMemoryInfo.restype = ctypes.c_int
            handle = k32.GetCurrentProcess()
            ok = psapi.GetProcessMemoryInfo(
                handle, ctypes.byref(counters), counters.cb
            )
            if ok:
                return counters.WorkingSetSize
        except Exception:
            pass
    return None


def mb(n):
    return "%.1f MB" % (n / (1024 * 1024)) if n is not None else "n/a"


class FakeUpstream(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        stream = bool(body.get("stream"))
        self.send_response(200)
        self.send_header("Content-Type",
                         "text/event-stream" if stream else "application/json")
        self.end_headers()
        if stream:
            for piece in ("ok",):
                chunk = {"choices": [{"delta": {"content": piece}}]}
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
            self.wfile.write(b"data: [DONE]\n\n")
        else:
            self.wfile.write(json.dumps({
                "choices": [{"message": {"role": "assistant",
                                          "content": "ok"}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 1},
            }).encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=200)
    parser.add_argument("--facts", type=int, default=1000)
    parser.add_argument("--warmup", type=int, default=20)
    args = parser.parse_args()

    import asyncio
    from cyrrus.config import validate_config
    from cyrrus.gateway import create_server
    from cyrrus.projector import Projector

    # Fake upstream so no real model is needed.
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), FakeUpstream)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    uport = upstream.server_address[1]

    db = os.path.join(tempfile.mkdtemp(prefix="cyrrus_footprint_"), "m.db")

    async def llm(messages):
        return "ok"

    config = validate_config({
        "provider": {"service": "custom",
                     "base_url": "http://127.0.0.1:%d/v1" % uport,
                     "model": "fake"},
        "memory": {"db_path": db},
        "gateway": {"api_key_env": None},
    })
    projector = Projector(
        {"core_lamp": {"content": "You are helpful."}},
        llm_call=llm,
        memory_db_path=db,
    )

    # Seed facts so retrieval/index work is representative.
    async def seed():
        for i in range(args.facts):
            await projector.memory.upsert(
                "bench", "fact_%04d" % i, "value number %d about topic %d"
                % (i, i % 37), 8)
    asyncio.run(seed())

    server = create_server(config, projector=projector,
                           host="127.0.0.1", port=0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.5)  # let warm-up thread settle

    base = "http://127.0.0.1:%d" % port
    idle = rss_bytes()

    def chat(i):
        body = json.dumps({
            "model": "fake",
            "messages": [{"role": "user",
                          "content": "question about topic %d?" % (i % 37)}],
        }).encode()
        req = urllib.request.Request(
            base + "/v1/chat/completions", data=body,
            headers={"Content-Type": "application/json"},
            method="POST")
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
        return (time.perf_counter() - t0) * 1000.0

    # Warmup requests (index build happens here for cold sessions).
    for i in range(args.warmup):
        chat(i)
    warm = rss_bytes()

    latencies = [chat(i) for i in range(args.requests)]
    loaded = rss_bytes()

    # Dependency count of the installed cyrrus dist.
    try:
        from importlib import metadata
        requires = metadata.requires("cyrrus") or []
        core_requires = [r for r in requires
                         if not r.startswith(("fastembed", "numpy",
                                              "onnxruntime", "gliner"))]
    except Exception:
        core_requires = ["?"]

    result = {
        "platform": sys.platform,
        "python": sys.version.split()[0],
        "facts_seeded": args.facts,
        "requests": args.requests,
        "rss_idle_mb": round(idle / 1048576, 1) if idle else None,
        "rss_warm_mb": round(warm / 1048576, 1) if warm else None,
        "rss_loaded_mb": round(loaded / 1048576, 1) if loaded else None,
        "latency_ms": {
            "median": round(statistics.median(latencies), 2),
            "p95": round(sorted(latencies)[int(len(latencies) * 0.95)], 2),
            "max": round(max(latencies), 2),
        },
        "core_dependencies": len(core_requires),
    }
    print(json.dumps(result, indent=2))

    server.shutdown()
    upstream.shutdown()


if __name__ == "__main__":
    main()
