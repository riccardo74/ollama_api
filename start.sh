#!/bin/bash
echo "Starting Ollama..."
ollama serve &
OLLAMA_PID=$!
sleep 5

# Verifica se Ollama è in esecuzione
if ! ps -p $OLLAMA_PID > /dev/null; then
    echo "Errore: Ollama non si è avviato correttamente"
    exit 1
fi

echo "Pulling model llama3.2-vision:11b..."
ollama pull llama3.2-vision:11b
sleep 10

echo "Starting FastAPI..."
uvicorn app:app --host 0.0.0.0 --port 7860