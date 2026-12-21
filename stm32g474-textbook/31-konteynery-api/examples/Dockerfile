# Пример из модуля 31: Python-сервис без зависимостей.
FROM python:3.12-slim

RUN useradd --create-home app
WORKDIR /app
COPY app.py .
RUN mkdir -p /app/data && chown app:app /app/data

USER app
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health')"
CMD ["python3", "app.py"]
