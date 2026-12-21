FROM python:3.12-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

FROM python:3.12-slim-bookworm
RUN useradd --uid 10001 --create-home supportiq \
    && install -d -o supportiq -g supportiq /data
WORKDIR /srv
ENV PATH=/srv/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CHROMA_DIR=/data/chroma
COPY --from=build /srv/.venv .venv
USER supportiq
# The search model (about 80 MB) goes into the image, so the first question does not wait for it.
RUN python -c "from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2 as M; M()(['ready'])"
COPY alembic.ini ./
COPY alembic alembic
COPY app app
COPY demo_knowledge demo_knowledge
COPY evaluation evaluation
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=6 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=4)"]
# One process: the search index and the rate limits are not shared between processes.
# Any proxy is trusted for the caller's address, because only the web container can reach this one.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]
