import json
import os
import time

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from backend import PRICE, make_backend
from limits import Bucket, Tenant

app = FastAPI()
app.state.backend = make_backend()


def load_tenants(text: str) -> dict[str, Tenant]:
    """'key:name:tokens_per_minute:max_parallel', separated by commas."""
    rows = [row.split(":") for row in text.split(",") if row]
    return {key: Tenant(name, Bucket(per_minute=int(rate)), max_parallel=int(parallel)) for key, name, rate, parallel in rows}


TENANTS = load_tenants(os.environ.get("TENANTS", ""))   # no keys in the code: this repository is public
VERSION = os.environ.get("VERSION", "dev")


class Ask(BaseModel):
    prompt: str = Field(min_length=1, max_length=20_000)
    max_tokens: int = Field(default=200, ge=1, le=1000)


def estimate(text: str) -> int:
    return len(text) // 4 + 1              # about 4 characters per token in English


@app.get("/health")
def health():
    return {"status": "ok", "version": VERSION}


@app.post("/v1/ask")
async def ask(body: Ask, request: Request, x_api_key: str = Header()):
    tenant = TENANTS.get(x_api_key)
    if tenant is None:
        raise HTTPException(401, "unknown API key")
    if tenant.running >= tenant.max_parallel:
        return JSONResponse({"error": "too many parallel requests"}, 429, {"Retry-After": "1"})
    reserved = estimate(body.prompt) + body.max_tokens
    if reserved > tenant.bucket.per_minute:
        raise HTTPException(413, "larger than your limit per minute")
    if wait := tenant.bucket.take(reserved):
        return JSONResponse({"error": "token limit reached"}, 429, {"Retry-After": str(int(wait) + 1)})
    tenant.running += 1
    return StreamingResponse(events(body, tenant, reserved), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "x-version": VERSION})


async def events(body: Ask, tenant: Tenant, reserved: int):
    start, first, out, finished = time.perf_counter(), None, 0, False
    source = app.state.backend.stream(body.prompt, body.max_tokens)
    try:
        async for piece in source:
            first = first or time.perf_counter() - start
            out += 1
            yield f"data: {json.dumps({'text': piece})}\n\n"
        finished = True
        yield "data: [DONE]\n\n"
    except Exception as error:             # the status code is long gone: report inside the stream
        yield f"data: {json.dumps({'error': type(error).__name__})}\n\n"
    finally:                               # normal end, error, or the client left
        await source.aclose()
        used = estimate(body.prompt) + out
        tenant.running -= 1
        tenant.stopped += not finished
        tenant.tokens_in += estimate(body.prompt)
        tenant.tokens_out += out
        tenant.bucket.give_back(reserved - used)
        cost = (estimate(body.prompt) * PRICE["in"] + out * PRICE["out"]) / 1e6
        print(json.dumps({"tenant": tenant.name, "out": out, "finished": finished, "usd": round(cost, 7),
                          "ttft_ms": round((first or 0) * 1000), "ms": round((time.perf_counter() - start) * 1000)}), flush=True)
