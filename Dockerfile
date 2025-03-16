FROM python:3.9

# Installa dipendenze di sistema
RUN apt-get update && apt-get install -y curl tar && rm -rf /var/lib/apt/lists/*

USER root
RUN mkdir -p /app/ollama_data && chmod 777 /app/ollama_data && chown -R 1000:1000 /app/ollama_data
# Imposta l'utente non-root
USER 1000

RUN curl -L https://github.com/ollama/ollama/releases/download/v0.6.0/ollama-linux-amd64.tgz -o /tmp/ollama.tgz && \
    tar -tzf /tmp/ollama.tgz

RUN mkdir -p /app/temp && \
    curl -L https://github.com/ollama/ollama/releases/download/v0.6.0/ollama-linux-amd64.tgz -o /tmp/ollama.tgz && \
    tar -xzf /tmp/ollama.tgz -C /app/temp && \
    mkdir -p /app/bin && \
    mv /app/temp/bin/ollama /app/bin/ollama && \
    chmod +x /app/bin/ollama && \
    mkdir -p /app/lib && \
    mv /app/temp/lib /app/lib && \
    rm -rf /tmp/ollama.tgz /app/temp


# Imposta variabili d'ambiente
ENV HOME=/app
ENV OLLAMA_HOME=/app/ollama_data
ENV PATH="/app/bin:${PATH}"

# Installa dipendenze Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia il resto del codice
COPY . .

# Scarica il modello (opzionale)
# RUN ollama pull llama3.2-vision:11b

# Espone la porta per FastAPI
EXPOSE 7860

# Copia e configura lo script di avvio
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh

# Avvia lo script
CMD ["/app/start.sh"]