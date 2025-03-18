from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import requests
import json
import uuid
import asyncio
from collections import defaultdict

app = FastAPI()
OLLAMA_URL = "http://localhost:11434/api/generate"
jobs = defaultdict(dict)  # Dizionario per salvare stato e risultati dei job

class ImageRequest(BaseModel):
    prompt: str
    images: list[str]

async def process_job(job_id: str, payload: dict):
    try:
        response = requests.post(OLLAMA_URL, json=payload, stream=False, timeout=3600)  # Timeout di 1 ora
        response.raise_for_status()
        result = response.json()
        jobs[job_id]["status"] = "completed"
        jobs[job_id]["result"] = result.get("response", "")
    except Exception as e:
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(e)

@app.post("/api/submit")
async def submit_job(request: ImageRequest):
    job_id = str(uuid.uuid4())  # Genera un ID univoco
    payload = {
        "model": "llama3.2-vision:11b",
        "prompt": request.prompt,
        "images": [img.split(",")[1] if img.startswith("data:image") else img for img in request.images]
    }
    jobs[job_id] = {"status": "pending", "result": None, "error": None}
    asyncio.create_task(process_job(job_id, payload))  # Elabora in background
    return {"job_id": job_id, "status": "submitted"}

@app.get("/api/result/{job_id}")
def get_result(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    return jobs[job_id]
