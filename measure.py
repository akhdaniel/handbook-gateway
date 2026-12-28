"""Measures a private Cloud Run service. Run it in Cloud Shell:  python3 measure.py URL"""
import functools
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

URL = sys.argv[1]
socket.getaddrinfo = functools.lru_cache(socket.getaddrinfo)   # look the address up once


def gcloud(*args):
    return subprocess.run(["gcloud", *args], capture_output=True, text=True, check=True).stdout.strip()


TOKEN = gcloud("auth", "print-identity-token")
KEY = gcloud("secrets", "versions", "access", "latest", "--secret=tenants").split(":")[0]


def health():
    start = time.perf_counter()
    r = urllib.request.Request(URL + "/health", headers={"Authorization": "Bearer " + TOKEN})
    body = json.load(urllib.request.urlopen(r, timeout=60))
    return time.perf_counter() - start, body


def ask(max_tokens=50):
    start, first, n = time.perf_counter(), None, 0
    r = urllib.request.Request(URL + "/v1/ask", json.dumps({"prompt": "hi", "max_tokens": max_tokens}).encode(),
                               {"Authorization": "Bearer " + TOKEN, "x-api-key": KEY, "content-type": "application/json"})
    try:
        for line in urllib.request.urlopen(r, timeout=60):
            if line.startswith(b"data: {"):
                first = first or time.perf_counter() - start
                n += 1
    except urllib.error.HTTPError as error:
        return error.code, 0, 0, time.perf_counter() - start
    return 200, n, first, time.perf_counter() - start


def without_token():
    try:
        return urllib.request.urlopen(URL + "/health", timeout=60).status
    except urllib.error.HTTPError as error:
        return error.code


t, body = health()
print(f"first request:    {t * 1000:5.0f} ms   {body}")
times = sorted(health()[0] for _ in range(20))
print(f"next 20 requests: {times[10] * 1000:5.0f} ms   (median)")
print(f"without a Google token: status {without_token()}")
code, n, first, total = ask()
print(f"one answer: status {code}, {n} tokens, first after {first * 1000:.0f} ms, all after {total * 1000:.0f} ms")
with ThreadPoolExecutor(8) as pool:
    rs = list(pool.map(lambda _: ask(), range(8)))
print(f"8 at the same time: status {[r[0] for r in rs]}, slowest {max(r[3] for r in rs) * 1000:.0f} ms")
