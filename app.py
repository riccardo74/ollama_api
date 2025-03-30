from fastapi import FastAPI, HTTPException
import asyncio
import aiohttp
import uuid
from pydantic import BaseModel
from collections import defaultdict
import json
import requests

app = FastAPI()
OLLAMA_URL = "http://localhost:11434/api/generate"
jobs = defaultdict(dict)

# Modello aggiornato con il campo callback_url
class ImageRequest(BaseModel):
    prompt: str
    images: list[str]
    callback_url: str | None = None

async def process_job(job_id: str, payload: dict):
    try:
        print(f"Invio a Ollama: {payload}")
        async with aiohttp.ClientSession() as session:
            async with session.post(OLLAMA_URL, json=payload, timeout=aiohttp.ClientTimeout(total=10800)) as response:
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "")
                if "application/x-ndjson" in content_type:
                    # Leggi il testo intero e dividi per righe
                    text = await response.text()
                    result_lines = [json.loads(line).get("response", "") for line in text.splitlines() if line.strip()]
                    result = "".join(result_lines)
                else:
                    result = await response.json()

            print(f"Risposta da Ollama: {result}")
            # Normalizza il risultato come stringa
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["result"] = result if isinstance(result, str) else result.get("response", "")

            # Aggiungi il supporto per il webhook
            callback_url = payload.get("callback_url")
            if callback_url:
                print(f"Invio webhook a {callback_url} per job {job_id}")
                async with session.post(
                    callback_url,
                    json={"job_id": job_id, "result": jobs[job_id]["result"]}
                ) as webhook_response:
                    if webhook_response.status != 200:
                        print(f"Errore nell'invio del webhook: {webhook_response.status}")
                    else:
                        print(f"Webhook inviato con successo a {callback_url}")

    except Exception as e:
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(e)
        print(f"Errore in process_job: {e}")

@app.post("/api/submit")
async def submit_job(request: ImageRequest):
    job_id = str(uuid.uuid4())
    payload = {
        "model": "llama3.2-vision:11b-instruct-q4_K_M",
        "prompt": request.prompt,
        "images": [img.split(",")[1] if img.startswith("data:image") else img for img in request.images],
        "callback_url": request.dict().get("callback_url")  # Passa il callback_url al payload
    }
    jobs[job_id] = {"status": "pending", "result": None, "error": None}
    asyncio.create_task(process_job(job_id, payload))
    return {"job_id": job_id, "status": "submitted"}

@app.get("/api/result/{job_id}")
def get_result(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    # Log di debug: stampa le informazioni sul job
    job_info = jobs[job_id]
    print(f"DEBUG - Job {job_id}: {job_info}")
    return job_info

if __name__ == "__main__":
    import uvicorn
    print("Starting OCR Server")
    uvicorn.run(app, host="0.0.0.0", port=7860)