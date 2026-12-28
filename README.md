# handbook-gateway

A small gateway between your users and an LLM: streaming, limits counted in tokens, one bucket per tenant, a cost line per answer. It's a course example, not a product.

Run it without a container:

    pip install -r requirements-dev.txt
    pytest -q
    TENANTS=my-key:me:6000:2 uvicorn gateway:app --port 8080

By default the answers come from `FakeBackend`: fixed words, no cost. Set `BACKEND=claude` and `ANTHROPIC_API_KEY` for a real model.

GitHub Actions builds the image and smoke-tests it. Docker on your laptop isn't needed.
