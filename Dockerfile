FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home voltix && mkdir /data && chown voltix /data
COPY app ./app
USER voltix
ENV VOLTIX_DB=/data/catalog.sqlite3
EXPOSE 8000
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
