FROM python:3.9

# Installa dipendenze di sistema e Ollama
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://ollama.com/install.sh | sh

WORKDIR /app

# Copia e installa le dipendenze Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia il codice dell'applicazione
COPY . .

# Espone la porta richiesta da HF Spaces
EXPOSE 7860

# Avvia Ollama in background e poi FastAPI
CMD bash -c "ollama serve & sleep 5 && uvicorn app:app --host 0.0.0.0 --port 7860"