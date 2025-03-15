FROM python:3.9
RUN apt-get update && apt-get install -y curl tar && rm -rf /var/lib/apt/lists/*
RUN curl -L https://github.com/ollama/ollama/releases/download/v0.6.0/ollama-linux-amd64.tgz -o /tmp/ollama.tgz && \
    tar -xzf /tmp/ollama.tgz -C /tmp/ && \
    mv /tmp/ollama-linux-amd64/bin/ollama /usr/bin/ollama && \
    chmod +x /usr/bin/ollama && \
    rm -rf /tmp/ollama.tgz /tmp/ollama-linux-amd64
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p /app/olama_data && chmod 777 /app/olama_data
EXPOSE 7860
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh
CMD ["/app/start.sh"]