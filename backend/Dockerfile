FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production DATA_DIR=/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m app && mkdir -p /data && chown app /data
USER app
# /data holds uploads (and the SQLite file when DATABASE_URL is not set). Mount a volume there:
# docker-compose does it for you; on Railway add a volume at /data. (No VOLUME line: Railway rejects it.)
EXPOSE 8000
# Hosting platforms (Railway, Render, Fly) pass the port in $PORT; default 8000 for docker-compose.
CMD gunicorn -w ${WEB_CONCURRENCY:-3} -b 0.0.0.0:${PORT:-8000} --access-logfile - wsgi:app
