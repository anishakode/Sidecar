FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv/sidecar

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home sidecar && mkdir logs && chown sidecar logs
COPY app ./app

USER sidecar
EXPOSE 8080
CMD ["python", "-m", "app.main"]
