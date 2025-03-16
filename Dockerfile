FROM python:3.9
# (Installazioni e setup precedenti)
WORKDIR /app
# Crea /app/ollama_data e cambia proprietà in modo che sia scrivibile dall'utente runtime
RUN mkdir -p /app/ollama_data && chmod 777 /app/ollama_data && chown -R 1000:1000 /app
# ... (altre istruzioni)

RUN apt-get update && apt-get install -y curl tar && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN mkdir -p /app/bin && \
    curl -L https://github.com/ollama/ollama/releases/download/v0.6.0/ollama-linux-amd64.tgz -o /tmp/ollama.tgz && \
    tar -xzf /tmp/ollama.tgz -C /tmp/ && \
    find /tmp/ -type f -name ollama -exec mv {} /app/bin/ollama \; && \
    chmod +x /app/bin/ollama && \
    rm -rf /tmp/ollama.tgz /tmp/ollama-linux-amd64
ENV HOME=/app
ENV OLLAMA_HOME=/app/.ollama
ENV PATH="/app/bin:${PATH}"
ENV OLLAMA_HOME="/app/olama_data"
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p /app/olama_data && chmod 777 /app/olama_data
EXPOSE 7860
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh
CMD ["/app/start.sh"]