FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 VOLTIX_DB=/data/voltix.sqlite VOLTIX_SEED_DEMO=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 voltix && mkdir /data && chown voltix:voltix /data
COPY voltix ./voltix
COPY frontend ./frontend
COPY data ./data
USER voltix
EXPOSE 8000
CMD ["uvicorn","voltix.api:app","--host","0.0.0.0","--port","8000","--workers","1"]
