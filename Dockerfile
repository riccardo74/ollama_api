FROM python:3.9

# Assicurati di essere root durante il build (default per python:3.9)
USER root

# Installa curl e tar
RUN apt-get update && apt-get install -y curl tar && rm -rf /var/lib/apt/lists/*

# Imposta la directory di lavoro
WORKDIR /app

# Crea la directory per i dati di Ollama e imposta i permessi
RUN mkdir -p /app/ollama_data && chmod 777 /app/ollama_data && chown -R root:root /app/ollama_data

# Usa /tmp per l'estrazione dell'archivio di Ollama
RUN mkdir -p /tmp/ollama_temp && \
    curl -L https://github.com/ollama/ollama/releases/download/v0.6.0/ollama-linux-amd64.tgz -o /tmp/ollama.tgz && \
    tar -xzf /tmp/ollama.tgz -C /tmp/ollama_temp --strip-components=1 && \
    mkdir -p /app/bin && \
    mv /tmp/ollama_temp/bin/ollama /app/bin/ollama && \
    chmod +x /app/bin/ollama && \
    mkdir -p /app/lib && \
    mv /tmp/ollama_temp/lib /app/lib && \
    rm -rf /tmp/ollama.tgz /tmp/ollama_temp

# Copia il file dei requisiti e installa le dipendenze Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia il resto dell'applicazione (inclusi i file FastAPI, start.sh, ecc.)
COPY . .

# Imposta la variabile d'ambiente per Ollama
ENV OLLAMA_HOME=/app/ollama_data

# Espone la porta dell'applicazione (7860)
EXPOSE 7860

# Imposta il file di avvio (assicurati che start.sh sia nella root del progetto)
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh

# Comando di avvio del container
CMD ["/app/start.sh"]
