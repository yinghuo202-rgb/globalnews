FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY app ./app
RUN pip install --upgrade pip && pip install .
COPY sources ./sources
COPY migrations ./migrations
RUN mkdir -p /app/data /app/archive /app/obsidian

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8787"]
