"""FastAPI server per l'invio dei job OCR su Ollama con metriche di tempi.

Questa versione restituisce subito una conferma di presa in carico,
propaga i timestamp di acknowledge, inizio e fine elaborazione e include
queste informazioni anche nel webhook.
"""

import asyncio
import json
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
import logging
from logging.handlers import RotatingFileHandler
from urllib.parse import urlparse, urlunparse

import aiohttp
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - [Job %(job_id)s] - %(message)s",
    handlers=[
        RotatingFileHandler("server.log", maxBytes=10 * 1024 * 1024, backupCount=5),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

app = FastAPI()
OLLAMA_URL = "http://localhost:11434/api/generate"
jobs = defaultdict(dict)
job_queue: asyncio.Queue = asyncio.Queue()


class ImageRequest(BaseModel):
    prompt: str
    images: list[str]
    callback_url: str | None = None
    job_id: str | None = None
    user_id: int | None = None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def truncate_images(payload: dict) -> dict:
    """Tronca il campo 'images' a 30 caratteri per il logging."""

    truncated_payload = payload.copy()
    if "images" in truncated_payload:
        truncated_payload["images"] = [
            img[:30] + "..." if len(img) > 30 else img for img in truncated_payload["images"]
        ]
    return truncated_payload


def _normalize_callback_url(callback_url: str | None) -> str | None:
    """Assicura che il callback punti all'endpoint /webhook se il path è vuoto."""

    if not callback_url:
        return None
    parsed = urlparse(callback_url)
    path = parsed.path or ""
    if path in {"", "/"}:
        parsed = parsed._replace(path="/webhook")
        return urlunparse(parsed)
    return callback_url


async def process_job(job_id: str, payload: dict):
    """Elabora il job OCR e invia il webhook se richiesto, includendo le metriche temporali."""

    start_time = _utcnow()
    jobs[job_id]["processing_start_time"] = start_time
    jobs[job_id]["status"] = "processing"
    logger.info("Inizio elaborazione job dalla coda", extra={"job_id": job_id})

    callback_url = _normalize_callback_url(payload.get("callback_url"))
    async with aiohttp.ClientSession() as session:
        if callback_url:
            try:
                await session.post(
                    callback_url,
                    json={
                        "job_id": job_id,
                        "status": "processing",
                        "acknowledged_at": jobs[job_id].get("acknowledged_at"),
                        "processing_started_at": start_time.isoformat(),
                        "user_id": payload.get("user_id"),
                    },
                    timeout=aiohttp.ClientTimeout(total=10),
                )
                jobs[job_id]["webhook_status"] = "processing_sent"
            except Exception as exc:  # pragma: no cover - il job deve continuare
                logger.warning(
                    "Impossibile notificare l'avvio del job a %s: %s", callback_url, exc, extra={"job_id": job_id}
                )

        try:
            timeout = aiohttp.ClientTimeout(total=21600)
            async with session.post(OLLAMA_URL, json=payload, timeout=timeout) as response:
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "")
                logger.debug("Content-Type ricevuto: %s", content_type, extra={"job_id": job_id})
                logger.debug("Intestazioni ricevute: %s", dict(response.headers), extra={"job_id": job_id})

                if "application/x-ndjson" in content_type:
                    text = await response.text()
                    logger.debug("Risposta NDJSON grezza: %s", text, extra={"job_id": job_id})
                    result_lines = [
                        json.loads(line).get("response", "") for line in text.splitlines() if line.strip()
                    ]
                    result = "".join(result_lines)
                else:
                    result = await response.json()
                    logger.debug(
                        "Risposta JSON grezza: %s", json.dumps(result, indent=4), extra={"job_id": job_id}
                    )

            end_time = _utcnow()
            jobs[job_id]["processing_end_time"] = end_time
            logger.info("Risposta elaborata da Ollama: %s", result, extra={"job_id": job_id})
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["result"] = result if isinstance(result, str) else result.get("response", "")

            if callback_url:
                logger.info("Invio webhook a %s", callback_url, extra={"job_id": job_id})
                for attempt in range(3):
                    try:
                        async with session.post(
                            callback_url,
                            json={
                                "job_id": job_id,
                                "result": jobs[job_id]["result"],
                                "user_id": payload.get("user_id"),
                                "acknowledged_at": jobs[job_id].get("acknowledged_at"),
                                "processing_started_at": jobs[job_id]
                                .get("processing_start_time")
                                .isoformat()
                                if jobs[job_id].get("processing_start_time")
                                else None,
                                "processing_completed_at": end_time.isoformat(),
                            },
                            timeout=aiohttp.ClientTimeout(total=30),
                        ) as webhook_response:
                            if webhook_response.status == 200:
                                logger.info(
                                    "Webhook inviato con successo a %s", callback_url, extra={"job_id": job_id}
                                )
                                jobs[job_id]["webhook_status"] = "success"
                                break
                            jobs[job_id]["webhook_status"] = f"failed: {webhook_response.status}"
                            logger.error(
                                "Errore nell'invio del webhook: %d", webhook_response.status, extra={"job_id": job_id}
                            )
                    except Exception as exc:  # pragma: no cover - resilienza rete
                        logger.error("Tentativo %d fallito: %s", attempt + 1, exc, extra={"job_id": job_id})
                        await asyncio.sleep(5)
                else:
                    logger.error("Webhook fallito dopo 3 tentativi", extra={"job_id": job_id})
                    jobs[job_id]["webhook_status"] = "failed after retries"

        except asyncio.TimeoutError:
            jobs[job_id]["status"] = "timeout"
            jobs[job_id]["error"] = "Processing timed out"
            logger.error("Timeout elaborazione job", extra={"job_id": job_id})
        except Exception as exc:  # pragma: no cover - protezione difensiva
            jobs[job_id]["status"] = "failed"
            jobs[job_id]["error"] = str(exc)
            logger.error("Errore in process_job: %s", exc, exc_info=True, extra={"job_id": job_id})


async def process_jobs_from_queue():
    while True:
        job_id, payload = await job_queue.get()
        await process_job(job_id, payload)
        job_queue.task_done()
        logger.debug("Job %s completato, task rimosso dalla coda", job_id, extra={"job_id": job_id})


@app.post("/api/submit")
async def submit_job_endpoint(request: ImageRequest):
    logger.info("Payload ricevuto: %s", request.dict(), extra={"job_id": "N/A"})
    job_id = request.job_id or str(uuid.uuid4())
    acknowledged_at = _utcnow()

    normalized_callback = _normalize_callback_url(request.callback_url)

    payload = {
        "model": "llama3.2-vision:11b-instruct-q4_K_M",
        "prompt": request.prompt,
        "images": [img.split(",")[1] if img.startswith("data:image") else img for img in request.images],
        "callback_url": normalized_callback,
        "user_id": request.user_id,
    }

    jobs[job_id] = {
        "status": "queued",
        "result": None,
        "error": None,
        "start_time": time.time(),
        "webhook_status": None,
        "user_id": request.user_id,
        "acknowledged_at": acknowledged_at.isoformat(),
    }

    await job_queue.put((job_id, payload))
    logger.info(
        "Job queued con payload: %s", json.dumps(truncate_images(payload), indent=4), extra={"job_id": job_id}
    )
    return {"job_id": job_id, "status": "queued", "acknowledged_at": acknowledged_at.isoformat()}


@app.get("/api/result/{job_id}")
def get_result(job_id: str):
    if job_id not in jobs:
        logger.warning("Job non trovato", extra={"job_id": job_id})
        raise HTTPException(status_code=404, detail="Job not found")
    job_info = jobs[job_id]
    logger.debug("Richiesta risultato: %s", json.dumps(job_info, indent=4), extra={"job_id": job_id})
    return job_info


@app.on_event("startup")
async def startup_event():
    logger.info("Avvio del worker per la coda dei job", extra={"job_id": "N/A"})
    asyncio.create_task(process_jobs_from_queue())


if __name__ == "__main__":
    import uvicorn

    logger.info("Avvio del server OCR su porta 7860", extra={"job_id": "N/A"})
    uvicorn.run(app, host="0.0.0.0", port=7860)
