FROM node:24.22.1-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN node -e 'for (const value of Object.values(require("./package-lock.json").packages)) { if (value.resolved && (new URL(value.resolved).origin !== "https://registry.npmjs.org" || !value.integrity)) throw Error("Unexpected dependency origin"); }' \
    && npm ci --ignore-scripts --no-audit --no-fund --registry=https://registry.npmjs.org
COPY frontend/ ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN printf 'export default {output:"standalone"};\n' > next.config.mjs \
    && npm run build -- --webpack

FROM mcv2-m71d1-7b3a91e6:hosted AS python_deps
FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NEXT_TELEMETRY_DISABLED=1 \
    OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
WORKDIR /app
COPY --from=python_deps /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node
COPY --chown=10001:10001 --from=frontend /build/.next/standalone /web
COPY --chown=10001:10001 --from=frontend /build/.next/static /web/.next/static
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
COPY data/engineering_docs ./data/engineering_docs
COPY ops/recruiter-offline/entrypoint.py ./entrypoint.py
RUN python -m pip check
USER 10001:10001
EXPOSE 13147
ENTRYPOINT ["python", "-B", "/app/entrypoint.py"]
