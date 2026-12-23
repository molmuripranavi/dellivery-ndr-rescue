FROM python:3.13-slim AS build
WORKDIR /srv
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
# Compiling now, not at every start, matters on a free host with a tenth of a processor.
RUN uv sync --locked --no-dev --compile-bytecode

FROM python:3.13-slim
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1
RUN useradd --system app
COPY --from=build /srv/.venv .venv
COPY alembic.ini ./
COPY migrations migrations
COPY app app
RUN python -m compileall -q app migrations
USER app
EXPOSE 8000
CMD ["python", "-m", "app.start"]
