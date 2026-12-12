# Reproducible environment for the CloudPulse research pipeline.
#
#   docker build -t cloudpulse .
#   docker run --rm -v "$PWD/data:/app/data" -v "$PWD/reports:/app/reports" cloudpulse download
#   docker run --rm -v "$PWD/data:/app/data" -v "$PWD/reports:/app/reports" cloudpulse compare
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies before copying the source, so code edits reuse the cached layer.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[viz]"

# Run as an unprivileged user; data and reports are mounted as volumes.
RUN useradd --create-home --shell /usr/sbin/nologin cloudpulse \
    && mkdir -p /app/data /app/reports \
    && chown -R cloudpulse:cloudpulse /app
USER cloudpulse

ENTRYPOINT ["cloudpulse"]
CMD ["--help"]
