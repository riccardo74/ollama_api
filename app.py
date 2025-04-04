from fastapi import FastAPI, HTTPException
import asyncio
import aiohttp
import uuid
from pydantic import BaseModel
from collections import defaultdict
import json
import logging
from logging.handlers import RotatingFileHandler

# Configurazione del logging con rotazione e con il campo extra "job_id"
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - [Job %(job_id)s] - %(message)s',
    handlers=[
        RotatingFileHandler("server.log", maxBytes=10*1024*1024, backupCount=5),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

app = FastAPI()
OLLAMA_URL = "http://localhost:11434/api/generate"
jobs = defaultdict(dict)

# Modello di richiesta aggiornato con un campo opzionale "job_id"
class ImageRequest(BaseModel):
    prompt: str
    images: list[str]
    callback_url: str | None = None
    job_id: str | None = None  # Campo opzionale: se presente, verrà usato come job_id

def truncate_images(payload: dict) -> dict:
    """Tronca il campo 'images' a 30 caratteri per il logging."""
    truncated_payload = payload.copy()
    if "images" in truncated_payload:
        truncated_payload["images"] = [img[:30] + "..." if len(img) > 30 else img for img in truncated_payload["images"]]
    return truncated_payload

async def process_job(job_id: str, payload: dict):
    """Elabora il job OCR e invia il webhook se richiesto."""
    try:
        logger.debug("Invio a Ollama per job: %s", json.dumps(truncate_images(payload), indent=4), extra={"job_id": job_id})
        async with aiohttp.ClientSession() as session:
            async with session.post(OLLAMA_URL, json=payload, timeout=aiohttp.ClientTimeout(total=10800)) as response:
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "")
                logger.debug("Content-Type ricevuto: %s", content_type, extra={"job_id": job_id})
                logger.debug("Intestazioni ricevute: %s", dict(response.headers), extra={"job_id": job_id})
                if "application/x-ndjson" in content_type:
                    text = await response.text()
                    logger.debug("Risposta NDJSON grezza: %s", text, extra={"job_id": job_id})
                    result_lines = [json.loads(line).get("response", "") for line in text.splitlines() if line.strip()]
                    result = "".join(result_lines)
                else:
                    result = await response.json()
                    logger.debug("Risposta JSON grezza: %s", json.dumps(result, indent=4), extra={"job_id": job_id})

            logger.info("Risposta elaborata da Ollama: %s", result, extra={"job_id": job_id})
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["result"] = result if isinstance(result, str) else result.get("response", "")

            callback_url = payload.get("callback_url")
            if callback_url:
                logger.info("Invio webhook a %s", callback_url, extra={"job_id": job_id})
                async with session.post(
                    callback_url,
                    json={"job_id": job_id, "result": jobs[job_id]["result"]}
                ) as webhook_response:
                    if webhook_response.status != 200:
                        logger.error("Errore nell'invio del webhook: %d", webhook_response.status, extra={"job_id": job_id})
                        jobs[job_id]["webhook_status"] = f"failed: {webhook_response.status}"
                    else:
                        logger.info("Job completato e webhook inviato con successo a %s", callback_url, extra={"job_id": job_id})
                        jobs[job_id]["webhook_status"] = "success"

    except Exception as e:
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(e)
        logger.error("Errore in process_job: %s", e, exc_info=True, extra={"job_id": job_id})

@app.post("/api/submit")
async def submit_job_endpoint(request: ImageRequest):
    # Usa il job_id fornito dal client se presente, altrimenti ne genera uno nuovo
    job_id = request.job_id if request.job_id is not None else str(uuid.uuid4())
    payload = {
        "model": "llama3.2-vision:11b-instruct-q4_K_M",
        "prompt": request.prompt,
        "images": [img.split(",")[1] if img.startswith("data:image") else img for img in request.images],
        "callback_url": request.callback_url
    }
    jobs[job_id] = {"status": "pending", "result": None, "error": None}
    logger.info("Job submitted con payload: %s", json.dumps(truncate_images(payload), indent=4), extra={"job_id": job_id})
    asyncio.create_task(process_job(job_id, payload))
    return {"job_id": job_id, "status": "submitted"}

@app.get("/api/result/{job_id}")
def get_result(job_id: str):
    if job_id not in jobs:
        logger.warning("Job non trovato", extra={"job_id": job_id})
        raise HTTPException(status_code=404, detail="Job not found")
    job_info = jobs[job_id]
    logger.debug("Richiesta risultato: %s", json.dumps(job_info, indent=4), extra={"job_id": job_id})
    return job_info

if __name__ == "__main__":
    import uvicorn
    logger.info("Avvio del server OCR su porta 7860", extra={"job_id": "N/A"})
    uvicorn.run(app, host="0.0.0.0", port=7860)