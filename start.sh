#!/bin/bash

# Imposta HOME e OLLAMA_HOME in modo coerente
export HOME=/app
export OLLAMA_HOME="/app/ollama_data"

# Assicurati che la directory OLLAMA_HOME esista e sia scrivibile
mkdir -p "$OLLAMA_HOME"
chmod 777 "$OLLAMA_HOME"

echo "Starting Ollama..."
/app/bin/ollama serve --port 7860 &  # Listen on port 7860 directly
OLLAMA_PID=$!

# Attendi che Ollama sia pronto sulla porta 7860
echo "Aspettando che Ollama sia pronto..."
until curl -s http://localhost:7860 > /dev/null; do  # Check port 7860
    if ! kill -0 $OLLAMA_PID 2>/dev/null; then
        echo "Errore: Ollama non si è avviato correttamente"
        exit 1
    fi
    echo "Ollama non ancora pronto, riprovo tra 1 secondo..."
    sleep 1
done
echo "Ollama è pronto sulla porta 7860!"

echo "Pulling model llama3.2-vision:11b..."
/app/bin/ollama pull llama3.2-vision:11b
if [ $? -ne 0 ]; then
    echo "Errore durante il pull del modello"
    exit 1
fi
echo "Modello scaricato con successo!"

# Remove socat lines
# Start socat to forward requests from 7860 to 34537
# socat TCP-LISTEN:7860,fork TCP:localhost:34537 &
# SOCAT_PID=$!

# echo "Ollama started successfully.  Forwarding requests from 7860 to 34537."

# Keep the script running
# wait $SOCAT_PID

echo "Starting FastAPI..."
exec uvicorn app:app --host 0.0.0.0 --port 7860