from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import requests
import base64

app = FastAPI()

#OLLAMA_URL = "http://ollama:11434/api/generate"  # Usa il nome del container come hostname
OLLAMA_URL = "http://localhost:11434/api/generate"

class ImageRequest(BaseModel):
    prompt: str
    images: list[str]

@app.post("/api/generate")
def generate_text(request: ImageRequest):
    print("Received request:", request.model_dump())  # Debug print
    try:
        # Rimuovi eventuali prefissi data URI se presenti
        images = [img.split(",")[1] if img.startswith("data:image") else img for img in request.images]
        payload = {
            "model": "llama3.2-vision:11b",  # Usa "llava" se hai installato llava
            "prompt": request.prompt,
            "images": images
        }
        response = requests.post(OLLAMA_URL, json=payload)
        response.raise_for_status()  # Solleva un'eccezione per codici di stato errati
        return response.json()
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=500, detail=f"Failed to communicate with Ollama API: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@app.get("/")
def root():
    return {"message": "Ollama Vision API is running!"}