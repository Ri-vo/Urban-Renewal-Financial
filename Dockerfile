FROM node:22.22.2-bookworm-slim@sha256:9f6d5975c7dca860947d3915877f85607946403fc55349f39b4bc3688448bb6e AS frontend-deps
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM frontend-deps AS frontend
COPY frontend/ ./
# Finance evidence binds the UI to the existing verified public notice dataset.
COPY services/review_ui/data/gocheok4_initial_sale_dataset.json /build/services/review_ui/data/
COPY services/review_ui/data/r5/official_pdf_check.json /build/services/review_ui/data/r5/
RUN npm run build

FROM python:3.12.13-slim-bookworm@sha256:4766d8b510c428e595d74b9cc5bbb2fae8e26316fffb4adc89908d79aacd58a2 AS python-base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

FROM python-base AS python-deps
COPY deploy/requirements-linux-amd64.lock /tmp/requirements.lock
RUN python -m venv /opt/venv && /opt/venv/bin/pip install \
    --disable-pip-version-check --no-cache-dir --require-hashes --only-binary=:all: \
    -r /tmp/requirements.lock && /opt/venv/bin/pip check

FROM python-base AS runtime
ARG VCS_REF=unknown
LABEL org.opencontainers.image.title="Peak" \
      org.opencontainers.image.version="0.0.2" \
      org.opencontainers.image.source="https://github.com/Ri-vo/Urban-Renewal-Financial" \
      org.peak.alpha-workspace-contract="1" \
      org.opencontainers.image.revision="$VCS_REF"
COPY --from=python-deps /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" URF_BIND_HOST=0.0.0.0 URF_PORT=8767
COPY --from=frontend /build/frontend/dist/ frontend/dist/
COPY domain/ domain/
COPY services/ services/
# The build context only admits the retained runtime evidence in .dockerignore.
COPY experiments/ experiments/
USER 10001:10001
EXPOSE 8767
HEALTHCHECK --interval=15s --timeout=15s --start-period=15s --retries=3 \
    CMD ["python", "-m", "services.review_ui.runtime", "probe"]
CMD ["python", "-m", "services.review_ui.server"]
