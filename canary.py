"""Sends real questions and compares the versions that answered.  python3 canary.py URL [NUMBER]"""
import functools
import json
import socket
import subprocess
import sys
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

URL, N = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 300
socket.getaddrinfo = functools.lru_cache(socket.getaddrinfo)   # look the address up once


def gcloud(*args):
    return subprocess.run(["gcloud", *args], capture_output=True, text=True, check=True).stdout.strip()


HEADERS = {"Authorization": "Bearer " + gcloud("auth", "print-identity-token"), "content-type": "application/json",
           "x-api-key": gcloud("secrets", "versions", "access", "latest", "--secret=tenants").split(":")[0]}
BODY = json.dumps({"prompt": "hi", "max_tokens": 5}).encode()


def ask(_):
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + "/v1/ask", BODY, HEADERS), timeout=60) as r:
            version, text = r.headers["x-version"], r.read().decode()
            return version, r.status, "[DONE]" in text, time.perf_counter() - start
    except urllib.error.HTTPError as error:
        return "-", error.code, False, time.perf_counter() - start


with ThreadPoolExecutor(6) as pool:
    results = defaultdict(list)
    for version, *rest in pool.map(ask, range(N)):
        results[version].append(rest)

print("version  answers  http 200  finished  failed   p95")
for version, rs in sorted(results.items()):
    ok, done = sum(r[0] == 200 for r in rs), sum(r[1] for r in rs)
    p95 = sorted(r[2] for r in rs)[int(len(rs) * 0.95)]
    print(f"{version:8} {len(rs):6} {ok:9} {done:9} {(len(rs) - done) / len(rs):7.1%} {p95 * 1000:5.0f} ms")
