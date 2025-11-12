FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        gcc \
        pkg-config \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml requirements.txt requirements-dev.txt README.md mvb.py /app/

RUN python -m pip install --upgrade pip \
    && pip install --no-cache-dir hatchling \
    && pip install --no-cache-dir -r requirements.txt -r requirements-dev.txt

COPY . /app

RUN pip install --no-cache-dir -e .

CMD ["mvb", "daily-run"]

