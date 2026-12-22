r"""The demo shop: one stdlib-only image that runs as gateway, model or prober.

prober --> gateway --> model
                  \--> redis   (request counter)
"""

import hashlib
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SAMPLES = [
    ("great phone and a lovely screen", "positive"),
    ("terrible battery and awful support", "negative"),
    ("an excellent camera I love it", "positive"),
    ("poor build and it broke fast", "negative"),
]


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def reserve(mb):
    """Stand-in for model weights / warm cache: resident memory for the process lifetime."""
    return b"x" * (mb << 20)


def burn():
    """Stand-in for tokenising / inference: a few tens of ms of real CPU per request."""
    hashlib.pbkdf2_hmac("sha256", b"x", b"y", 250_000)


def serve(routes):
    class Handler(BaseHTTPRequestHandler):
        def handle_any(self):
            fn = routes.get(self.path)
            if fn is None:
                return self.reply(404, {"error": "not found"})
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                self.reply(200, fn(json.loads(body or b"{}")))
            except Exception as e:
                log(f"level=error path={self.path} msg={str(e)!r}")
                self.reply(503, {"error": str(e)})

        do_GET = do_POST = handle_any

        def reply(self, code, obj):
            data = json.dumps(obj).encode()
            try:
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except BrokenPipeError:
                pass  # the caller gave up waiting

        def log_message(self, *_):
            pass

    log("level=info msg='listening on 8080'")
    ThreadingHTTPServer(("", 8080), Handler).serve_forever()


def post(url, obj, timeout):
    req = urllib.request.Request(url, json.dumps(obj).encode())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def model():
    path, threshold = os.environ["MODEL_PATH"], float(os.environ["THRESHOLD"])
    os.environ["LICENSE_KEY"]  # required at start-up
    try:
        with open(path) as f:
            weights = json.load(f)
    except OSError as e:
        log(f"level=fatal msg='cannot load model' MODEL_PATH={path} error={e.strerror!r}")
        sys.exit(1)
    buffer = reserve(48)
    log(f"level=info msg='model loaded' path={path} mb={len(buffer) >> 20}")

    def score(req):
        burn()
        s = sum(weights.get(w, 0) for w in re.findall(r"\w+", req["text"].lower()))
        label = "positive" if s > threshold else "negative"
        log(f"level=info text={req['text']!r} score={s} threshold={threshold} label={label}")
        return {"label": label}

    serve({"/healthz": lambda _: {"ok": True}, "/score": score})


def redis_incr():
    host, port = os.environ["REDIS_ADDR"].split(":")
    try:
        with socket.create_connection((host, int(port)), timeout=3) as s:
            s.sendall(f"AUTH {os.environ['REDIS_PASSWORD']}\r\nINCR requests\r\n".encode())
            replies = s.makefile("rb")
            for _ in range(2):
                line = replies.readline().decode().strip()
                if not line or line.startswith("-"):
                    raise OSError(line or "connection closed")
    except OSError as e:
        raise RuntimeError(f"redis {host}:{port}: {e}") from e


def gateway():
    url, max_chars = os.environ["MODEL_URL"], int(os.environ["MAX_CHARS"])
    buffer = reserve(48)
    log(f"level=info msg='cache warmed' mb={len(buffer) >> 20}")

    def predict(req):
        burn()
        redis_incr()
        try:
            return post(url + "/score", {"text": req["text"][:max_chars]}, timeout=6)
        except (urllib.error.URLError, OSError) as e:
            raise RuntimeError(f"model {url}: {e}") from e

    serve({"/healthz": lambda _: {"ok": True}, "/predict": predict})


def prober():
    """Synthetic user. Knows the right answers and logs what it experienced."""
    i = 0
    while True:
        text, want = SAMPLES[i % len(SAMPLES)]
        i += 1
        start = time.monotonic()
        try:
            got = post("http://gateway:8080/predict", {"text": text}, timeout=10)["label"]
            detail = f"expected={want} got={got}"
            result = "ok" if got == want else "wrong_answer"
        except urllib.error.HTTPError as e:
            result, detail = "error", f"status={e.code} body={e.read().decode()}"
        except Exception as e:
            result, detail = "error", f"gateway:8080 {e}"
        ms = int((time.monotonic() - start) * 1000)
        if result == "ok" and ms > 1000:
            result = "slow"
        log(f"check=predict result={result} latency_ms={ms} {detail}")
        time.sleep(2)


if __name__ == "__main__":
    {"gateway": gateway, "model": model, "prober": prober}[sys.argv[1]]()
