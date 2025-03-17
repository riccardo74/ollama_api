#!/bin/bash

# Imposta HOME e OLLAMA_HOME in modo coerente
export HOME=/app
export OLLAMA_HOME="/app/ollama_data"

# Assicurati che la directory OLLAMA_HOME esista e sia scrivibile
mkdir -p "$OLLAMA_HOME"
chmod 777 "$OLLAMA_HOME"

echo "Starting Ollama..."
/app/bin/ollama serve &
OLLAMA_PID=$!

