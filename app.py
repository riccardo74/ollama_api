from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import requests
import base64
import json

app = FastAPI()

# OLLAMA_URL configurato per il container
OLLAMA_URL = "http://localhost:11434/api/generate"

class ImageRequest(BaseModel):
    prompt: str
    images: list[str]

@app.post("/api/generate")
def generate_text(request: ImageRequest):
    print("Received request:", request.model_dump())
    try:
        # Se presente, rimuovi eventuali prefissi data URI
        images = [img.split(",")[1] if img.startswith("data:image") else img for img in request.images]
        payload = {
            "model": "llama3.2-vision:11b",
            "prompt": request.prompt,
            "images": images
        }
        # Invia la richiesta senza streaming per ora
        response = requests.post(OLLAMA_URL, json=payload)
        response.raise_for_status()
        
        return response.json()
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=500, detail=f"Failed to communicate with Ollama API: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@app.get("/")
def root():
    return {"message": "Ollama Vision API is running!"}