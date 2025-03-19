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

class ImageRequest(BaseModel):
    prompt: str
    images: list[str]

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
                    result_lines = []
                    for line in text.splitlines():
                        if line.strip():
                            try:
                                data = json.loads(line)
                                # Assumiamo che ogni linea contenga un campo "response"
                                result_lines.append(data.get("response", ""))
                            except Exception as e:
                                print("Errore nel parsing di una linea NDJSON:", e)
                    result = "".join(result_lines)
                else:
                    result = await response.json()

        print(f"Risposta da Ollama: {result}")
        jobs[job_id]["status"] = "completed"
        jobs[job_id]["result"] = result.get("response", "")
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
        "images": [img.split(",")[1] if img.startswith("data:image") else img for img in request.images]
    }
    jobs[job_id] = {"status": "pending", "result": None, "error": None}
    asyncio.create_task(process_job(job_id, payload))
    return {"job_id": job_id, "status": "submitted"}

@app.get("/api/result/{job_id}")
def get_result(job_id, timeout=120):
    try:
        print(f"Interrogando {base_url}/api/result/{job_id}...")
        response = requests.get(f"{base_url}/api/result/{job_id}", verify=True, timeout=timeout)
        response.raise_for_status()
        result = response.json()
        # Se il risultato è una stringa, prova a decodificarla come JSON
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except json.JSONDecodeError:
                # Se non riesce a decodificarlo, incapsula la stringa in un dizionario
                result = {"status": "failed", "result": None, "error": result}
        print(f"Risposta ricevuta: {result}")
        return result
    except requests.exceptions.RequestException as e:
        print(f"Errore nella richiesta GET: {e}")
        if 'response' in locals():
            print(f"Contenuto della risposta: {response.text}")
        return {"status": "error", "error": str(e)}
