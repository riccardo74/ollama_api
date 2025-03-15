FROM python:3.9

# Installa dipendenze di sistema
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Scarica manualmente il binario di Ollama (versione specifica)
RUN curl -L https://github.com/ollama/ollama/releases/download/v0.1.29/ollama-linux-amd64 -o /usr/bin/ollama \
    && chmod +x /usr/bin/ollama

WORKDIR /app

# Copia e installa le dipendenze Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia il codice dell'applicazione
COPY . .

# Crea una directory scrivibile per Ollama e imposta i permessi
RUN mkdir -p /app/ollama_data && chmod 777 /app/ollama_data

# Imposta la variabile d'ambiente per Ollama
ENV OLLAMA_HOME=/app/ollama_data

# Espone la porta richiesta da HF Spaces
EXPOSE 7860

# Script di avvio
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh
CMD ["/app/start.sh"]