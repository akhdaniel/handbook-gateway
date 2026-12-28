FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

# changes rarely: this layer comes from the cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# changes often: only this layer is rebuilt
COPY backend.py gateway.py limits.py ./

RUN useradd --uid 10001 app
USER 10001

CMD ["sh", "-c", "exec uvicorn gateway:app --host 0.0.0.0 --port ${PORT:-8080}"]
