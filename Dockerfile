FROM python:3.12-slim

WORKDIR /app

# System deps needed by pdfplumber / reportlab
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p instance/reports uploads

EXPOSE 5000

ENV FLASK_APP=app.py \
    FLASK_DEBUG=false

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "app:app"]
