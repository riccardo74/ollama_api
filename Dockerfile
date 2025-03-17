# Stage 1: Build
FROM python:3.9-slim AS builder

# Installa le dipendenze di sistema necessarie (solo durante la build)
RUN apt-get update && apt-get install -y curl tar && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Crea le directory necessarie per ollama
RUN mkdir -p /app/ollama_data /app/bin

# Scarica e installa il binario di Ollama
RUN curl -L https://github.com/ollama/ollama/releases/download/v0.6.0/ollama-linux-amd64.tgz -o /tmp/ollama.tgz && \
    tar -xzf /tmp/ollama.tgz -C /tmp/ && \
    find /tmp/ -type f -name ollama -exec mv {} /app/bin/ollama \; && \
    chmod +x /app/bin/ollama && \
    rm -rf /tmp/ollama.tgz /tmp/ollama-linux-amd64

# Installa le dipendenze Python in una directory separata
COPY requirements.txt .
RUN pip install --prefix=/install --no-cache-dir -r requirements.txt

# Stage 2: Immagine finale
FROM python:3.9-slim

WORKDIR /app

# Copia le dipendenze Python installate
COPY --from=builder /install /usr/local

# Copia il codice dell'applicazione e il binario di Ollama
COPY . .
COPY --from=builder /app/bin /app/bin
COPY --from=builder /app/ollama_data /app/ollama_data

# Imposta le variabili d'ambiente
ENV PATH="/app/bin:${PATH}"
ENV HOME=/app
ENV OLLAMA_HOME="/app/ollama_data"

# Assicura che la directory ollama_data sia scrivibile
RUN mkdir -p /app/ollama_data && chmod -R 777 /app/ollama_data

# Espone la porta su cui gira l'app (7860)
EXPOSE 7860

# Rende eseguibile lo script di avvio
RUN chmod +x /app/start.sh

# Crea un utente non-root e passa a quell'utente
RUN useradd --create-home appuser
USER appuser

# Comando di avvio
CMD ["/app/start.sh"]
