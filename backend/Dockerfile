FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --system juancho \
    && useradd --system --gid juancho \
       --create-home juancho

COPY requirements.lock.txt .

RUN python -m pip install \
    --no-cache-dir \
    -r requirements.lock.txt

COPY --chown=juancho:juancho . .

USER juancho

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
