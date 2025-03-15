#!/bin/bash
#!/bin/bash
export HOME=/app/olama_data
export OLLAMA_HOME=/app/olama_data
echo "Starting Olama..."
echo "OLLAMA_HOME is set to: $OLLAMA_HOME"
echo "HOME is set to: $HOME"
olama serve > /app/olama_data/olama.log 2>&1 &
OLLAMA_PID=$!
sleep 5
if [ -z "$(ps -p $OLLAMA_PID)" ]; then
    echo "Errore: Olama non si è avviato correttamente"
    echo "Contenuto del log di Olama:"
    cat /app/olama_data/olama.log
    exit 1
fi
echo "Pulling model llama3.2-vision:11b..."
olama pull llama3.2-vision:11b > /app/olama_data/pull.log 2>&1
if [ $? -ne 0 ]; then
    echo "Errore durante il pull del modello:"
    cat /app/olama_data/pull.log
    exit 1
fi
sleep 10
echo "Starting FastAPI..."
uvicorn app:app --host 0.0.0.0 --port 7860