FROM python:3.9
RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*
RUN curl -L https://github.com/ollama/ollama/releases/download/v0.6.0/ollama-linux-amd64.tgz -o /usr/bin/ollama && chmod +x /usr/bin/ollama
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p /app/ollama_data && chmod 777 /app/ollama_data
ENV OLLAMA_HOME=/app/ollama_data
EXPOSE 7860
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh
CMD ["/app/start.sh"]