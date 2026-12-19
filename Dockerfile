FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py boostly-backup.sqlite3 ./
COPY public ./public
ENV DB_PATH=/data/adservice.sqlite3
CMD ["python", "run.py"]
