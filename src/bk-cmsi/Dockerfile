ARG IMAGE=hub.bktencent.com/blueking/python
ARG TAG=3.14-tencentos4

FROM ${IMAGE}:${TAG} AS runtime

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LC_ALL=C.UTF-8 \
    LANG=C.UTF-8 \
    UV_PROJECT_ENVIRONMENT=/usr/local/

RUN dnf install -y \
    gcc \
    mysql-devel \
    && dnf clean all \
    && rm -rf /var/cache/dnf


FROM runtime AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /uvx /bin/

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev


FROM runtime AS final

COPY --from=builder /usr/local /usr/local
COPY bkcmsi /app/bkcmsi
COPY bin /app/bin
COPY data /app/data
COPY support-files /app/support-files
COPY manage.py README.md /app/

CMD ["/app/bin/start.sh"]
