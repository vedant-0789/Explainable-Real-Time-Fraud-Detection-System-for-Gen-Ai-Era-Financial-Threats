# Two stages: build the frontend with Node, serve everything from Python.
#
# The API serves the built frontend itself rather than running a second nginx
# container. One process means one URL, which removes the CORS and port
# mismatch that broke the v0 prototype, and free hosting tiers generally give
# you one web process anyway.

FROM node:20-slim AS frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# The browser model lives in public/ and is copied by the build.
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    AEGISX_ENV=production
WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 curl \
 && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY aegisx/ ./aegisx/
COPY backend/ ./backend/
COPY models/ ./models/
COPY results/ ./results/
COPY docs/ ./docs/
COPY data/authored/ ./data/authored/
COPY --from=frontend /app/dist ./frontend/dist

# Run as a non-root user. The sqlite file needs a writable directory.
RUN useradd --create-home --uid 10001 aegisx \
 && mkdir -p /app/var && chown -R aegisx:aegisx /app/var
USER aegisx
ENV AEGISX_DATABASE_URL=sqlite:////app/var/aegisx.db

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

# Single worker on purpose: the rate limiter keeps its counters in process, so
# more workers would silently multiply the effective limit. Documented in
# backend/app/security.py.
CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
