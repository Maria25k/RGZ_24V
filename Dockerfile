# ---------- Этап 1: builder — зависимости в виртуальном окружении ----------
FROM python:3.12 AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build
# requirements.txt копируем и ставим до кода: слой с зависимостями кэшируется
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---------- Этап 2: runtime — только окружение и код ----------
FROM python:3.12-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Непривилегированный пользователь
RUN groupadd --system app \
    && useradd --system --gid app --home-dir /srv/app --shell /usr/sbin/nologin app

COPY --from=builder /opt/venv /opt/venv

WORKDIR /srv/app
COPY app/ ./app/
COPY scripts/ ./scripts/

USER app
EXPOSE 8000

# curl в slim-образе нет, поэтому проверяем /health через python -c
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
