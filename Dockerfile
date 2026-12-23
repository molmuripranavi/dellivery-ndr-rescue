FROM python:3.13-slim AS build
WORKDIR /srv
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

FROM python:3.13-slim
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1
RUN useradd --system app
COPY --from=build /srv/.venv .venv
COPY alembic.ini ./
COPY migrations migrations
COPY app app
USER app
EXPOSE 8000
# Hosting platforms choose the port through $PORT.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
