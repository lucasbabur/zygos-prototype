# Zygos demo app. Build from the repo root:
#   docker build -f app/Dockerfile --build-arg BUNDLE_URL=<release tar.gz URL> -t zygos-app .
# Runtime: listens on $PORT (default 8000), health check at /healthz. CPU only, no torch.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv

COPY app/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

ARG BUNDLE_URL=""
COPY app/fetch_bundle.py ./fetch_bundle.py
RUN python fetch_bundle.py "$BUNDLE_URL" /srv/bundle && rm fetch_bundle.py

COPY app/server ./server
# Shared pair score (numpy only), the same file the research report uses.
COPY src/zygos/__init__.py ./zygos/__init__.py
COPY src/zygos/pair ./zygos/pair
COPY app/static ./static

RUN useradd --create-home --uid 10001 zygos
USER zygos
ENV ZYGOS_BUNDLE_DIR=/srv/bundle PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/healthz'%os.environ['PORT'],timeout=4)"
CMD ["sh", "-c", "exec uvicorn server.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
