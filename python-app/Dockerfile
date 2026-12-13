FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_MODE=server

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

EXPOSE 5000

CMD ["sh", "-c", "if [ \"$APP_MODE\" = \"load-generator\" ]; then exec python app.py; else exec gunicorn -w 2 --threads 2 --timeout 60 -b 0.0.0.0:5000 app:app; fi"]
