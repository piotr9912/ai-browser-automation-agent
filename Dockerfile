FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright RELAY_DB=/data/relay.sqlite3 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -r requirements.txt && python -m playwright install --with-deps --only-shell chromium && mkdir -p /data && chown 10001:10001 /data && chmod -R a+rX /ms-playwright && rm -rf /var/lib/apt/lists/*
COPY relay relay
COPY tests tests
USER 10001:10001
EXPOSE 8012
CMD ["python","-m","uvicorn","relay.app:app","--host","0.0.0.0","--port","8012","--no-proxy-headers","--no-access-log"]
