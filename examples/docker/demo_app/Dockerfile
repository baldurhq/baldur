FROM python:3.15-slim@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /repo

# Third-party deps installed at build time. Baldur itself is editable-installed
# at runtime from the repo mounted at /repo by the compose service (the demo
# app modules — settings/urls/views — live in examples/docker/demo_app and are
# resolved by running manage.py from that directory). This mirrors the testbed
# app Dockerfiles: the local package cannot be installed at build time because
# the repo is a runtime volume, not a build-context copy.
RUN pip install "django>=4.2"

CMD ["bash", "-lc", "pip install -e '.[django,django-api,prometheus,opentelemetry]' && cd examples/docker/demo_app && python manage.py migrate --noinput && exec python manage.py runserver 0.0.0.0:8000 --noreload"]

EXPOSE 8000
