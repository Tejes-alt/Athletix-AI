FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FORWARDED_ALLOW_IPS="*"

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
      libgl1 libglib2.0-0 libegl1 libgles2 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 athletix \
    && useradd --uid 10001 --gid athletix --create-home --shell /usr/sbin/nologin athletix

COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=300 --retries=10 -r requirements.txt

COPY --chown=athletix:athletix app app
COPY --chown=athletix:athletix scripts scripts

RUN python -m scripts.setup_model && chmod 644 models/* \
    && mkdir -p /app/private_videos /app/private_exports \
    && chown -R athletix:athletix /app

USER athletix

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS:-*}\""]
