FROM python:3.11-slim

# Evita la scrittura di file .pyc e bufferizzazione output
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Installa dipendenze di sistema necessarie per curl_cffi e certificati
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copia i requisiti e installa le dipendenze Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia il codice sorgente
COPY . .

# Directory per la persistenza del database SQLite e log
RUN mkdir -p /app/data /app/logs

# Volume per salvare database e log fuori dal container
# Espone la porta per la dashboard web
EXPOSE 8000

CMD ["python", "server.py"]
