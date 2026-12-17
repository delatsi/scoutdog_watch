#!/usr/bin/env python3
"""Optional local pacing/retry proxy for the model endpoint (operator side).

Why it exists: Requesty's free-tier models are rate-limited, and on an account
with a zero balance a throttled request sometimes comes back as HTTP 402
("balance too low") instead of 429. OpenClaw treats 402 as a billing failure
and stops the turn. This proxy spaces requests out and retries 402/429 with
backoff, so a free-tier key can run a multi-turn demo. It changes nothing
about the request or the response and is not needed with a funded account.

    python3 scripts/model_retry_proxy.py            # listens on 127.0.0.1:18790
    openclaw --profile sundayclub config set models.providers.requesty.baseUrl \
        http://127.0.0.1:18790/v1

Stdlib only. Honors HTTPS_PROXY and the system CA settings.
"""
import http.client
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = os.environ.get("MODEL_UPSTREAM", "https://router.requesty.ai")
PORT = int(os.environ.get("MODEL_PROXY_PORT", "18790"))
MIN_GAP = float(os.environ.get("MODEL_PROXY_MIN_GAP_SECONDS", "3"))
BACKOFF = [3, 6, 12, 20, 30, 45, 60, 60]
RETRY_STATUS = {402, 429}
HOP = {"connection", "keep-alive", "transfer-encoding", "content-length", "host",
       "proxy-authorization", "te", "upgrade", "accept-encoding"}

_lock = threading.Lock()
_last = [0.0]


def pace():
    with _lock:
        wait = _last[0] + MIN_GAP - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("[model-proxy] " + fmt % args + "\n")

    def _forward(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        for attempt in range(len(BACKOFF) + 1):
            pace()
            req = urllib.request.Request(UPSTREAM + self.path, data=body, headers=headers,
                                         method=self.command)
            try:
                resp = urllib.request.urlopen(req, timeout=600)
            except urllib.error.HTTPError as e:
                if e.code in RETRY_STATUS and attempt < len(BACKOFF):
                    self.log_message("upstream %s, retry %d in %ss", e.code, attempt + 1,
                                     BACKOFF[attempt])
                    e.read()
                    time.sleep(BACKOFF[attempt])
                    continue
                resp = e
            except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
                self.send_error(502, f"upstream unreachable: {e}")
                return
            break
        self.send_response(resp.status if hasattr(resp, "status") else resp.code)
        for k, v in resp.headers.items():
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            while True:
                chunk = resp.read1(8192) if hasattr(resp, "read1") else resp.read(8192)
                if not chunk:
                    break
                self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_GET = do_POST = _forward


if __name__ == "__main__":
    print(f"[model-proxy] 127.0.0.1:{PORT} -> {UPSTREAM} "
          f"(min gap {MIN_GAP}s, retries on {sorted(RETRY_STATUS)})", file=sys.stderr)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
