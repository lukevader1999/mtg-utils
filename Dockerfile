# TODO: Tag um den Digest ergänzen (python:3.12-slim@sha256:...), sobald ein Docker-Host verfügbar ist.
# Codex-CLI für den KI-Chat: Node samt Paket aus dem Node-Image übernehmen (Version fest, wegen der Lieferkette)
FROM node:22-slim AS codex
RUN npm install -g @openai/codex@0.179.0

FROM python:3.12-slim
COPY --from=codex /usr/local/bin/node /usr/local/bin/node
COPY --from=codex /usr/local/lib/node_modules/@openai /usr/local/lib/node_modules/@openai
RUN ln -s ../lib/node_modules/@openai/codex/bin/codex.js /usr/local/bin/codex

WORKDIR /app
COPY pyproject.toml README.md ./
COPY mtg_utils ./mtg_utils
RUN pip install --no-cache-dir . \
    && groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 --no-create-home app \
    && mkdir /data /cache /home/app && chown 1000:1000 /data /cache /home/app

USER 1000:1000
ENV MTG_UTILS_DATA_DIR=/data \
    MTG_UTILS_CACHE_DIR=/cache \
    MTG_UTILS_HOST=0.0.0.0 \
    HOME=/home/app \
    CODEX_HOME=/data/codex \
    PYTHONUNBUFFERED=1
VOLUME ["/data", "/cache"]
EXPOSE 8000

# Kein curl im Image; der Kartenindex lädt im Hintergrund, der Server antwortet vorher (Tag-Daten dagegen vor dem Start)
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status == 200 else 1)"]

CMD ["mtg-utils", "serve"]
