FROM python:3.11-slim

WORKDIR /srv/echoself
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

COPY pyproject.toml ./
COPY echoself ./echoself
COPY web ./web
COPY scripts ./scripts
RUN pip install ".[postgres]"

RUN useradd -m echoself && mkdir -p var/media && chown -R echoself: /srv/echoself
USER echoself

EXPOSE 8000
# API (compose overrides command for the worker container)
CMD ["python", "-m", "uvicorn", "echoself.main:app", "--host", "0.0.0.0", "--port", "8000"]
