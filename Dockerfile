# syntax=docker/dockerfile:1
# Strudy yayın sunucusu: hazır çıktıları ve web uygulamasını sunar. GPU, model veya ffmpeg içermez.
#   docker build -t strudy .
#   docker run -p 8765:8765 -v /srv/strudy-data:/data:ro --env-file .env strudy
# Ayrıntılar: reader/DEPLOY.md

# 1) Web uygulaması (Expo, react-native-web). Kit kaynakları sabit committen indirilir.
FROM node:22-bookworm-slim AS web
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* && corepack enable && corepack prepare pnpm@10.30.1 --activate
WORKDIR /build
COPY reader/app/ ./
# Web sürümü sunucuyla aynı adresten çalışır. Ayrı bir API adresi gerekiyorsa derlemede ver.
ARG EXPO_PUBLIC_STRUDY_API_URL=
ENV EXPO_PUBLIC_STRUDY_API_URL=${EXPO_PUBLIC_STRUDY_API_URL} CI=1 EXPO_NO_TELEMETRY=1
RUN node sync-kit.mjs && pnpm install --frozen-lockfile && pnpm run build:web

# 2) Sunucu: yalnızca Python standart kütüphanesi.
FROM python:3.12-slim AS server
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    STRUDY_MODE=published STRUDY_HOST=0.0.0.0 STRUDY_PORT=8765 \
    STRUDY_OUTPUT=/data STRUDY_APP_DIR=/srv/app
RUN useradd --system --uid 10001 --home-dir /srv strudy
WORKDIR /srv/reader
COPY reader/serve.py reader/api.py reader/config.py reader/strudy_mcp.py ./
COPY --from=web /build/dist /srv/app
USER strudy
EXPOSE 8765
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s \
  CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"STRUDY_PORT\"]}/api/v1/health',timeout=4)"
CMD ["python", "serve.py"]
