# Stage 1: Build
FROM python:3.9-slim AS builder

# Install system dependencies
RUN apt-get update && apt-get install -y curl tar && rm -rf /var/lib/apt/lists/*
WORKDIR /app

# Create directories
RUN mkdir -p /app/ollama_data /app/bin

# Download and install Ollama
RUN curl -L https://github.com/ollama/ollama/releases/download/v0.6.0/ollama-linux-amd64.tgz -o /tmp/ollama.tgz && \
    tar -xzf /tmp/ollama.tgz -C /tmp/ && \
    find /tmp/ -type f -name ollama -exec mv {} /app/bin/ollama \; && \
    chmod +x /app/bin/ollama && \
    rm -rf /tmp/ollama.tgz /tmp/ollama-linux-amd64

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --prefix=/install --no-cache-dir -r requirements.txt

# Stage 2: Final Image
FROM python:3.9-slim
WORKDIR /app

# Install dependencies for the final image (including socat)
RUN apt-get update && apt-get install -y curl socat && rm -rf /var/lib/apt/lists/*

# Copy from builder stage
COPY --from=builder /install /usr/local
COPY --from=builder /app/bin /app/bin
COPY --from=builder /app/ollama_data /app/ollama_data

# Copy application code
COPY . .

# Set environment variables
ENV PATH="/app/bin:${PATH}"
ENV HOME=/app
ENV OLLAMA_HOME="/app/ollama_data"

# Create and set permissions for Ollama data directory
RUN mkdir -p /app/ollama_data /app/.ollama && \
    chown -R 1000:1000 /app/ollama_data /app/.ollama && \
    chmod -R 777 /app/ollama_data /app/.ollama

# Expose port
EXPOSE 7860

# Make start.sh executable
RUN chmod +x /app/start.sh

# Create non-root user
RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser

# Command to run the application
CMD ["/app/start.sh"]