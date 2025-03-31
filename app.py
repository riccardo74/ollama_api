from fastapi import FastAPI, HTTPException
import asyncio
import aiohttp
import uuid
from pydantic import BaseModel
from collections import defaultdict
import json
import logging

# Configurazione del logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("server.log"),  # Salva i log in un file
        logging.StreamHandler()  # Mostra i log anche su console
    ]
)
logger = logging.getLogger(__name__)

app = FastAPI()
OLLAMA_URL = "http://localhost:11434/api/generate"
jobs = defaultdict(dict)

class ImageRequest(BaseModel):
    prompt: str
    images: list[str]
    callback_url: str | None = None

async def process_job(job_id: str, payload: dict):
    """Elabora il job OCR e invia il webhook se richiesto."""
    try:
        logger.debug("Invio a Ollama per job %s: %s", job_id, json.dumps(payload, indent=4))
        async with aiohttp.ClientSession() as session:
            async with session.post(OLLAMA_URL, json=payload, timeout=aiohttp.ClientTimeout(total=10800)) as response:
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "")
                logger.debug("Content-Type ricevuto per job %s: %s", job_id, content_type)
                if "application/x-ndjson" in content_type:
                    text = await response.text()
                    logger.debug("Risposta NDJSON grezza per job %s: %s", job_id, text)
                    result_lines = [json.loads(line).get("response", "") for line in text.splitlines() if line.strip()]
                    result = "".join(result_lines)
                else:
                    result = await response.json()
                    logger.debug("Risposta JSON grezza per job %s: %s", job_id, json.dumps(result, indent=4))

            logger.info("Risposta elaborata da Ollama per job %s: %s", job_id, result)
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["result"] = result if isinstance(result, str) else result.get("response", "")

            callback_url = payload.get("callback_url")
            if callback_url:
                logger.info("Invio webhook a %s per job %s", callback_url, job_id)
                async with session.post(
                    callback_url,
                    json={"job_id": job_id, "result": jobs[job_id]["result"]}
                ) as webhook_response:
                    if webhook_response.status != 200:
                        logger.error("Errore nell'invio del webhook per job %s: %d", job_id, webhook_response.status)
                    else:
                        logger.info("Webhook inviato con successo a %s per job %s", callback_url, job_id)

    except Exception as e:
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(e)
        logger.error("Errore in process_job per job %s: %s", job_id, e)

@app.post("/api/submit")
async def submit_job(request: ImageRequest):
    job_id = str(uuid.uuid4())
    payload = {
        "model": "llama3.2-vision:11b-instruct-q4_K_M",
        "prompt": request.prompt,
        "images": [img.split(",")[1] if img.startswith("data:image") else img for img in request.images],
        "callback_url": request.dict().get("callback_url")
    }
    jobs[job_id] = {"status": "pending", "result": None, "error": None}
    logger.info("Job %s submitted con payload: %s", job_id, json.dumps(payload, indent=4))
    asyncio.create_task(process_job(job_id, payload))
    return {"job_id": job_id, "status": "submitted"}

@app.get("/api/result/{job_id}")
def get_result(job_id: str):
    if job_id not in jobs:
        logger.warning("Job %s non trovato", job_id)
        raise HTTPException(status_code=404, detail="Job not found")
    job_info = jobs[job_id]
    logger.debug("Richiesta risultato per job %s: %s", job_id, json.dumps(job_info, indent=4))
    return job_info

if __name__ == "__main__":
    import uvicorn
    logger.info("Avvio del server OCR su porta 7860")
    uvicorn.run(app, host="0.0.0.0", port=7860)