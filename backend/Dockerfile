FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OCR_CONF_THRESHOLD=0.70

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

ARG PADDLE_VERSION=3.1.1
ARG PADDLE_INSTALL_SOURCE=

COPY requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt
RUN if [ -n "$PADDLE_INSTALL_SOURCE" ]; then \
      pip install --no-cache-dir --force-reinstall --no-deps "paddlepaddle==${PADDLE_VERSION}" -f "$PADDLE_INSTALL_SOURCE"; \
    else \
      pip install --no-cache-dir --force-reinstall --no-deps "paddlepaddle==${PADDLE_VERSION}"; \
    fi

COPY app /app/app
COPY static /app/static

EXPOSE 8790

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8790", "--workers", "1"]
