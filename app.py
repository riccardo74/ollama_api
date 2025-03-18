from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import requests
import json

app = FastAPI()

# Aggiorna l’URL in base alla porta effettivamente in uso da Ollama
OLLAMA_URL = "http://localhost:11434/api/generate"

class ImageRequest(BaseModel):
    prompt: str
    images: list[str]

@app.post("/api/generate")
def generate_text(request: ImageRequest):
    print("Received request:", request.model_dump())
    try:
        # Rimuovi eventuali prefissi data URI nelle immagini
        images = [img.split(",")[1] if img.startswith("data:image") else img for img in request.images]
        payload = {
            "model": "llama3.2-vision:11b",
            "prompt": request.prompt,
            "images": images
        }
        # Richiesta con stream abilitato
        response = requests.post(OLLAMA_URL, json=payload, stream=True)
        response.raise_for_status()

        def generate():
            # Itera sui chunk della risposta e restituisci ogni riga (aggiungendo il newline)
            for line in response.iter_lines():
                if line:
                    print("Sending chunk:", line.decode("utf-8"))
                    yield line.decode("utf-8") + "\n"
        return StreamingResponse(generate(), media_type="application/json")
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=500, detail=f"Failed to communicate with Ollama API: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@app.get("/")
def root():
    return {"message": "Ollama Vision API is running!"}
