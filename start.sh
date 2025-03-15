#!/bin/bash
export HOME=/app/ollama_data
export OLLAMA_HOME=/app/ollama_data
echo "Starting Ollama..."
echo "OLLAMA_HOME is set to: $OLLAMA_HOME"
echo "HOME is set to: $HOME"
ollama serve > /app/ollama_data/ollama.log 2>&1 &
OLLAMA_PID=$!
sleep 5
if ! kill -0 $OLLAMA_PID 2>/dev/null; then
    echo "Errore: Ollama non si è avviato correttamente"
    echo "Contenuto del log di Ollama:"
    cat /app/ollama_data/ollama.log
    exit 1
fi
echo "Pulling model llama3.2-vision:11b..."
ollama pull llama3.2-vision:11b > /app/ollama_data/pull.log 2>&1
if [ $? -ne 0 ]; then
    echo "Errore durante il pull del modello:"
    cat /app/ollama_data/pull.log
    exit 1
fi
sleep 10
echo "Starting FastAPI..."
uvicorn app:app --host 0.0.0.0 --port 7860