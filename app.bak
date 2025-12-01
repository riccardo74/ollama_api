from fastapi import FastAPI, HTTPException
import asyncio
import aiohttp
import uuid
from pydantic import BaseModel
from collections import defaultdict
import json
import logging
from logging.handlers import RotatingFileHandler
import time

# Configurazione del logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - [Job %(job_id)s] - %(message)s',
    handlers=[
        RotatingFileHandler("server.log", maxBytes=10*1024*1024, backupCount=5),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Inizializzazione dell'app FastAPI
app = FastAPI()
OLLAMA_URL = "http://localhost:11434/api/generate"
jobs = defaultdict(dict)
job_queue = asyncio.Queue()

# Modello di richiesta aggiornato per includere user_id
class ImageRequest(BaseModel):
    prompt: str
    images: list[str]
    callback_url: str | None = None
    job_id: str | None = None
    user_id: int | None = None  # Nuovo campo per l'identificativo dell'utente

def truncate_images(payload: dict) -> dict:
    """Tronca il campo 'images' a 30 caratteri per il logging."""
    truncated_payload = payload.copy()
    if "images" in truncated_payload:
        truncated_payload["images"] = [
            img[:30] + "..." if len(img) > 30 else img 
            for img in truncated_payload["images"]
        ]
    return truncated_payload

async def process_job(job_id: str, payload: dict):
    """Elabora il job OCR e invia il webhook se richiesto, includendo user_id nel payload."""
    start_time = time.time()
    jobs[job_id]["processing_start_time"] = start_time
    jobs[job_id]["status"] = "processing"
    logger.info("Inizio elaborazione job dalla coda", extra={"job_id": job_id})

    try:
        async with aiohttp.ClientSession() as session:
            # Timeout di 6 ore per la richiesta a Ollama
            timeout = aiohttp.ClientTimeout(total=21600)  # 6 ore
            async with session.post(OLLAMA_URL, json=payload, timeout=timeout) as response:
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

            # Invio del webhook, se specificato
            callback_url = payload.get("callback_url")
            if callback_url:
                logger.info("Invio webhook a %s", callback_url, extra={"job_id": job_id})
                for attempt in range(3):
                    try:
                        async with session.post(
                            callback_url,
                            json={
                                "job_id": job_id, 
                                "result": jobs[job_id]["result"],
                                "user_id": payload.get("user_id")
                            },
                            timeout=aiohttp.ClientTimeout(total=30)
                        ) as webhook_response:
                            if webhook_response.status == 200:
                                logger.info("Webhook inviato con successo a %s", callback_url, extra={"job_id": job_id})
                                jobs[job_id]["webhook_status"] = "success"
                                break
                            else:
                                logger.error("Errore nell'invio del webhook: %d", webhook_response.status, extra={"job_id": job_id})
                                jobs[job_id]["webhook_status"] = f"failed: {webhook_response.status}"
                    except Exception as e:
                        logger.error("Tentativo %d fallito: %s", attempt + 1, e, extra={"job_id": job_id})
                        await asyncio.sleep(5)
                else:
                    logger.error("Webhook fallito dopo 3 tentativi", extra={"job_id": job_id})
                    jobs[job_id]["webhook_status"] = "failed after retries"

    except asyncio.TimeoutError:
        jobs[job_id]["status"] = "timeout"
        jobs[job_id]["error"] = f"Processing timed out after {int(time.time() - start_time)} seconds"
        logger.error("Timeout elaborazione job dopo %d secondi", int(time.time() - start_time), extra={"job_id": job_id})
    except Exception as e:
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(e)
        logger.error("Errore in process_job: %s", e, exc_info=True, extra={"job_id": job_id})

async def process_jobs_from_queue():
    """Worker che processa i job dalla coda in modo sequenziale."""
    while True:
        job_id, payload = await job_queue.get()
        await process_job(job_id, payload)
        job_queue.task_done()
        logger.debug("Job %s completato, task rimosso dalla coda", job_id, extra={"job_id": job_id})

@app.post("/api/submit")
async def submit_job_endpoint(request: ImageRequest):
    """Sottomette un job alla coda, rispettando il job_id e propagando l'user_id se fornito."""
    logger.info("Payload ricevuto: %s", request.dict(), extra={"job_id": "N/A"})
    job_id = request.job_id  # Usa il job_id fornito dal client, se presente
    if not job_id:
        job_id = str(uuid.uuid4())
        logger.info("Nessun job_id fornito dal client, generato: %s", job_id, extra={"job_id": job_id})
    # Costruiamo il payload includendo anche l'user_id, se presente
    payload = {
        "model": "llama3.2-vision:11b-instruct-q4_K_M",
        "prompt": request.prompt,
        "images": [img.split(",")[1] if img.startswith("data:image") else img for img in request.images],
        "callback_url": request.callback_url,
        "user_id": request.user_id
    }
    jobs[job_id] = {
        "status": "queued",
        "result": None,
        "error": None,
        "start_time": time.time(),
        "webhook_status": None,
        "user_id": request.user_id
    }
    await job_queue.put((job_id, payload))
    logger.info("Job queued con payload: %s", json.dumps(truncate_images(payload), indent=4), extra={"job_id": job_id})
    return {"job_id": job_id, "status": "queued"}

@app.get("/api/result/{job_id}")
def get_result(job_id: str):
    """Restituisce lo stato e il risultato di un job, includendo l'user_id se presente."""
    if job_id not in jobs:
        logger.warning("Job non trovato", extra={"job_id": job_id})
        raise HTTPException(status_code=404, detail="Job not found")
    job_info = jobs[job_id]
    logger.debug("Richiesta risultato: %s", json.dumps(job_info, indent=4), extra={"job_id": job_id})
    return job_info

@app.on_event("startup")
async def startup_event():
    """Avvia il worker della coda all'avvio del server."""
    logger.info("Avvio del worker per la coda dei job", extra={"job_id": "N/A"})
    asyncio.create_task(process_jobs_from_queue())

if __name__ == "__main__":
    import uvicorn
    logger.info("Avvio del server OCR su porta 7860", extra={"job_id": "N/A"})
    uvicorn.run(app, host="0.0.0.0", port=7860)
