FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home appuser
COPY app app
COPY web web
COPY reports/evaluation.json reports/evaluation.json
RUN mkdir -p /app/var && chown -R appuser:appuser /app
USER appuser
ENV DATABASE_PATH=/app/var/app.sqlite3
EXPOSE 8188
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8188/api/health')"
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8188", "--no-access-log"]
