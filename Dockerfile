# 1) сборка интерфейса
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2) API + интерфейс в одном образе
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.8.0 /uv /usr/local/bin/uv
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
ENV UV_COMPILE_BYTECODE=1
RUN uv sync --frozen --no-dev
COPY backend/app ./app
COPY data/teams/basic /app/data/teams/basic
COPY data/teams/advanced /app/data/teams/advanced
COPY --from=web /web/dist /app/frontend/dist

ENV DATABASE_URL=sqlite:////data/oee.db PLANT_UTC_OFFSET=5
VOLUME /data
EXPOSE 8000
ENV PATH="/app/backend/.venv/bin:$PATH"
# PORT задаёт хостинг (Render и др.), по умолчанию 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --timeout-graceful-shutdown 3"]
