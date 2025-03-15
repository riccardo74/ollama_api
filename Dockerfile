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

# Crea una directory per i dati di Ollama e imposta i permessi
RUN mkdir -p /app/.ollama && chmod 777 /app/.ollama

# Imposta la variabile d'ambiente per dire a Ollama dove salvare i dati
ENV OLLAMA_HOME=/app/.ollama

# Espone la porta richiesta da HF Spaces
EXPOSE 7860

# Avvia Ollama in background e poi FastAPI
CMD bash -c "ollama serve & sleep 5 && ollama pull llama3.2-vision:11b & sleep 10 && uvicorn app:app --host 0.0.0.0 --port 7860"