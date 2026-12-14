FROM node:24.22.1-bookworm-slim@sha256:be8204d4bd327363357f532187b752ff62759c31bedf98e9e18fc08c9cbd605c AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN node -e 'for (const value of Object.values(require("./package-lock.json").packages)) { if (value.resolved && (new URL(value.resolved).origin !== "https://registry.npmjs.org" || !value.integrity)) throw Error("Unexpected dependency origin"); }' \
    && npm ci --ignore-scripts --no-audit --no-fund --registry=https://registry.npmjs.org
COPY frontend/tsconfig.json frontend/postcss.config.mjs ./
COPY frontend/app ./app
COPY frontend/components ./components
COPY frontend/lib ./lib
ENV NEXT_TELEMETRY_DISABLED=1
RUN --network=none printf 'export default {output:"standalone"};\n' > next.config.mjs \
    && npm run build -- --webpack

FROM python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1 AS python_deps
COPY requirements-hosted-linux-amd64.lock /tmp/requirements.lock
RUN python -m pip --isolated install --disable-pip-version-check --no-cache-dir \
    --only-binary=:all: --require-hashes --index-url https://pypi.org/simple \
    -r /tmp/requirements.lock && python -m pip check

FROM python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1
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
COPY ops/recruiter-offline/rehearsal-runtime.py ./rehearsal_runtime.py
COPY ops/recruiter-offline/reviewer-ingress.mjs ./reviewer-ingress.mjs
RUN python -m pip check
USER 10001:10001
ENTRYPOINT ["python", "-B", "/app/entrypoint.py"]
