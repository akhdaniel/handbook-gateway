import asyncio
import json

import httpx
import pytest

import gateway
from backend import FakeBackend
from limits import Bucket, Tenant


@pytest.fixture(autouse=True)
def fresh():
    gateway.app.state.backend = FakeBackend(ttft=0.01, gap=0.001)
    gateway.TENANTS.clear()
    gateway.TENANTS["k"] = Tenant("test", Bucket(per_minute=300), max_parallel=2)


def post(body, key="k"):
    async def go():
        transport = httpx.ASGITransport(gateway.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            return await c.post("/v1/ask", json=body, headers={"x-api-key": key})
    return asyncio.run(go())


def test_streams_every_token():
    lines = [l for l in post({"prompt": "hi", "max_tokens": 5}).text.split("\n\n") if l]
    assert lines[-1] == "data: [DONE]"
    assert json.loads(lines[0][6:])["text"] == "word0 "
    assert len(lines) == 6


def test_unknown_key():
    assert post({"prompt": "hi"}, key="nope").status_code == 401


def test_bad_input():
    assert post({"prompt": ""}).status_code == 422
    assert post({"prompt": "hi", "max_tokens": 10 ** 6}).status_code == 422


def test_token_limit_and_retry_after():
    assert post({"prompt": "hi", "max_tokens": 200}).status_code == 200
    r = post({"prompt": "hi", "max_tokens": 200})
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_unused_tokens_are_returned():
    async def go():
        t = gateway.TENANTS["k"]
        t.bucket.take(201)
        stream = gateway.events(gateway.Ask(prompt="hi", max_tokens=200), t, 201)
        t.running += 1
        await anext(stream)
        await stream.aclose()                                   # what the server does when the client leaves
        return t
    t = asyncio.run(go())
    assert t.running == 0 and t.stopped == 1 and t.bucket.level > 290
    assert gateway.app.state.backend.active == 0


def test_tenants_come_from_the_environment():
    t = gateway.load_tenants("abc:acme:6000:8,def:tiny:600:2")
    assert t["abc"].name == "acme" and t["def"].bucket.per_minute == 600 and t["def"].max_parallel == 2
    assert gateway.load_tenants("") == {}


def test_error_is_visible_only_inside_the_stream():
    gateway.app.state.backend = FakeBackend(ttft=0, gap=0, error_rate=1)
    answer = post({"prompt": "hi", "max_tokens": 5})
    assert answer.status_code == 200
    assert "ConnectionError" in answer.text and "[DONE]" not in answer.text
    assert answer.headers["x-version"] == gateway.VERSION
