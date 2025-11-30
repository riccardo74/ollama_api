# Stage 1: Build
FROM python:3.11-slim AS builder

# Installa dipendenze di sistema necessarie (curl e tar)
RUN apt-get update && apt-get install -y curl tar && rm -rf /var/lib/apt/lists/*
WORKDIR /app

# Crea le directory per ollama e copia il binario
RUN mkdir -p /app/ollama_data /app/bin


# RUN curl -L https://github.com/ollama/ollama/releases/download/v0.6.0/ollama-linux-amd64.tgz -o /tmp/ollama.tgz && \
#     tar -xzf /tmp/ollama.tgz -C /tmp/ && \
#     find /tmp/ -type f -name ollama -exec mv {} /app/bin/ollama \; && \
#     chmod +x /app/bin/ollama && \
#     rm -rf /tmp/ollama.tgz /tmp/ollama-linux-amd64

RUN curl -fsSL https://ollama.com/download/ollama-linux-amd64.tgz -o /tmp/ollama.tgz && \
    tar -xzf /tmp/ollama.tgz -C /tmp/ && \
    find /tmp -type f -name ollama -exec mv {} /app/bin/ollama \; && \
    chmod +x /app/bin/ollama && \
    rm -rf /tmp/ollama.tgz /tmp/ollama-linux-amd64


# Installa le dipendenze Python in una directory separata
COPY requirements.txt .

RUN pip install --prefix=/install --no-cache-dir -r requirements.txt

# Stage 2: Immagine finale
FROM python:3.11-slim
WORKDIR /app

# Installa curl anche nella fase finale
RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*


# Copia le dipendenze e il binario da builder
COPY --from=builder /install /usr/local
COPY --from=builder /app/bin /app/bin
COPY --from=builder /app/ollama_data /app/ollama_data

# Copia il resto del codice dell'applicazione
COPY . .

# Imposta le variabili d'ambiente
ENV PATH="/app/bin:${PATH}"
ENV HOME=/app
ENV OLLAMA_HOME="/app/ollama_data"

# Pre-crea le directory necessarie e assegna i permessi corretti
RUN mkdir -p /app/ollama_data /app/.ollama && \
    chown -R 1000:1000 /app/ollama_data /app/.ollama && \
    chmod -R 777 /app/ollama_data /app/.ollama

# Espone la porta dell'applicazione
EXPOSE 7860

# Rende eseguibile lo script di avvio
RUN chmod +x /app/start.sh

# Crea un utente non-root e imposta la proprietà di /app
RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser


CMD ["/app/start.sh"]