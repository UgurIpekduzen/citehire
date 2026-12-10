# The image of the API (docker-compose.yaml, profile `app`): Python 3.12 and
# the locked packages, nothing of the project itself. The code, `.env` and
# `data/` are the folder of the clone, mounted at /app, so a person who
# installs nothing but Docker still runs the code they cloned and keeps their
# files where they are.
#
# Pinned by tag and digest like every image of the project (the base image is
# the one uv publishes with Python 3.12): to move to a newer one, pull it,
# read the digest with `docker images --digests` and change both.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim@sha256:e5b65587bce7de595f299855d7385fe7fca39b8a74baa261ba1b7147afa78e58

# The packages live outside /app: the mounted folder hides anything the image
# keeps there. No download of another Python, no bytecode written (the user
# of the container cannot write beside the packages).
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH

WORKDIR /build
# Only the files that decide the packages are copied (see .dockerignore), so
# a change of the code never rebuilds this layer.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-install-project

WORKDIR /app
