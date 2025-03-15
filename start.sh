#!/bin/bash
# Imposta HOME e OLLAMA_HOME in modo coerente
export HOME=/app
export OLLAMA_HOME="/app/ollama_data"

# Assicurati che la directory OLLAMA_HOME esista e sia scrivibile
mkdir -p "$OLLAMA_HOME"
chmod 777 "$OLLAMA_HOME"

echo "Starting Ollama..."
/app/bin/ollama serve > "$OLLAMA_HOME/ollama.log" 2>&1 &
OLLAMA_PID=$!

sleep 5
if ! kill -0 $OLLAMA_PID 2>/dev/null; then
    echo "Errore: Ollama non si è avviato correttamente"
    echo "Contenuto del log di Ollama:"
    cat "$OLLAMA_HOME/ollama.log"
    exit 1
fi

echo "Pulling model llama3.2-vision:11b..."
/app/bin/ollama pull llama3.2-vision:11b > "$OLLAMA_HOME/pull.log" 2>&1
if [ $? -ne 0 ]; then
    echo "Errore durante il pull del modello:"
    cat "$OLLAMA_HOME/pull.log"
    exit 1
fi

sleep 10
echo "Starting FastAPI..."
uvicorn app:app --host 0.0.0.0 --port 7860
