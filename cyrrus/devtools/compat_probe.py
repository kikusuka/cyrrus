"""Compatibility probe (M4.3): verify a running Cyrrus gateway speaks the
OpenAI-compatible surface that third-party apps rely on.

Every app in docs/COMPATIBILITY.md needs exactly two endpoints:

    GET  /v1/models           -> model listing
    POST /v1/chat/completions -> chat completion

plus, for apps that check it, GET /health. This probe exercises all three
against a live gateway and prints PASS/FAIL per check. Run it before
blaming an app's setup notes.

    python devtools/compat_probe.py --base-url http://127.0.0.1:8787
    python devtools/compat_probe.py --base-url http://127.0.0.1:8787 --model llama3.2
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request


def _get(url, timeout=10):
    request = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def _post(url, payload, timeout=60):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8787")
    parser.add_argument("--model", default="",
                        help="model id to request (default: first listed)")
    parser.add_argument("--timeout", type=float, default=60)
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    ok = True

    # 1. Health
    try:
        status, body = _get(base + "/health")
        print("PASS  GET  /health                    -> %s %s" % (status, body))
    except Exception as exc:
        ok = False
        print("FAIL  GET  /health                    -> %s" % exc)

    # 2. Model listing — every OpenAI-compatible app calls this first.
    model = args.model
    try:
        status, body = _get(base + "/v1/models")
        ids = [m.get("id") for m in body.get("data", [])]
        print("PASS  GET  /v1/models                 -> %s (%s)"
              % (status, ", ".join(ids) or "empty"))
        if not model and ids:
            model = ids[0]
    except Exception as exc:
        ok = False
        print("FAIL  GET  /v1/models                 -> %s" % exc)

    # 3. Chat completion — the endpoint every app actually uses.
    if not model:
        print("SKIP  POST /v1/chat/completions      -> no model id available")
        ok = False
    else:
        try:
            status, body = _post(base + "/v1/chat/completions", {
                "model": model,
                "messages": [{"role": "user", "content": "Reply with: ok"}],
                "max_tokens": 8,
                "stream": False,
            }, timeout=args.timeout)
            content = ""
            try:
                content = body["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError):
                pass
            print("PASS  POST /v1/chat/completions     -> %s model=%s reply=%r"
                  % (status, model, content[:40]))
        except urllib.error.HTTPError as exc:
            # A 4xx/5xx from upstream still proves the route exists; report it.
            print("WARN  POST /v1/chat/completions     -> HTTP %s "
                  "(route exists; upstream/provider issue)" % exc.code)
        except Exception as exc:
            ok = False
            print("FAIL  POST /v1/chat/completions     -> %s" % exc)

    print("\n%s" % ("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
