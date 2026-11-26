FROM python:3.12.9-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MOCK_WOO_HOST=0.0.0.0 \
    MOCK_WOO_PORT=8107

WORKDIR /app

COPY tests/mock_woo_api.py /app/mock_woo_api.py

RUN useradd --create-home --shell /usr/sbin/nologin appuser && chown -R appuser:appuser /app

USER appuser

EXPOSE 8107

CMD ["python", "/app/mock_woo_api.py"]
