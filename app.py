"""
FastAPI server per orchestrare job OCR verso Ollama persistendo lo stato
nel database Postgres (Neon). Pensato per l'esecuzione su Hugging Face
Spaces: tutte le credenziali del DB vengono lette da variabili
ambiente (JOB_DB_* oppure DB_* come fallback) e la tabella `jobs` viene
inizializzata all'avvio se non esiste.

Questa versione non invia webhook: il client legge direttamente lo stato
dei job dal database.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Dict, Tuple

import aiohttp
from fastapi import FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel

# Consente di importare i moduli condivisi del repository quando viene
# eseguito da Hugging Face. L'albero su HF può essere superficiale (es. /app/app.py)
# quindi evitiamo di assumere la presenza di un terzo livello di parent.
HERE = Path(__file__).resolve()
PATH_CANDIDATES = [HERE.parent, HERE.parent.parent]
REPO_ROOT = HERE.parent
for candidate in PATH_CANDIDATES:
    if candidate and candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.append(str(candidate))
    if candidate and (candidate / "app").exists():
        REPO_ROOT = candidate
        break

from app.db_common import get_job_db_config, resolve_driver  # noqa: E402
from scripts import jobs_model  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - [Job %(job_id)s] - %(message)s",
    handlers=[
        RotatingFileHandler("server.log", maxBytes=10 * 1024 * 1024, backupCount=5),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

app = FastAPI(title="OCR Job Orchestrator (HF + Neon)")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2-vision:11b-instruct-q4_K_M")
JOB_QUEUE: asyncio.Queue[Tuple[str, Dict[str, Any]]] = asyncio.Queue()
JOBS_STATE: defaultdict[str, Dict[str, Any]] = defaultdict(dict)


class ImageRequest(BaseModel):
    prompt: str
    images: list[str]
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


def _log_db_target():
    db_conf = get_job_db_config()
    driver = resolve_driver(db_conf)
    host = db_conf.get("host") or "<unset>"
    database = db_conf.get("database") or "<unset>"
    sslmode = db_conf.get("sslmode") or "default"
    logger.info(
        "Job DB target resolved as driver=%s host=%s database=%s sslmode=%s",
        driver,
        host,
        database,
        sslmode,
        extra={"job_id": "N/A"},
    )


async def _init_jobs_table():
    await asyncio.to_thread(jobs_model.init_jobs_table)


async def _insert_job(job_id: str, prompt: str, callback_url: str | None, request_payload: dict):
    await asyncio.to_thread(jobs_model.insert_job, job_id, prompt, callback_url, request_payload)


async def _update_job(**kwargs):
    await asyncio.to_thread(jobs_model.update_job, **kwargs)


async def _get_job(job_id: str):
    return await asyncio.to_thread(jobs_model.get_job, job_id)


async def process_job(job_id: str, payload: dict):
    start_time = _utcnow()
    JOBS_STATE[job_id]["processing_start_time"] = start_time
    JOBS_STATE[job_id]["status"] = "processing"
    logger.info("Inizio elaborazione job dalla coda", extra={"job_id": job_id})

    await _update_job(
        job_id=job_id,
        status="processing",
        acknowledged_at=JOBS_STATE[job_id].get("acknowledged_at"),
        started_at=start_time,
    )

    async with aiohttp.ClientSession() as session:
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
            JOBS_STATE[job_id]["processing_end_time"] = end_time
            JOBS_STATE[job_id]["status"] = "completed"
            JOBS_STATE[job_id]["result"] = result if isinstance(result, str) else result.get("response", "")
            execution_time = (end_time - start_time).total_seconds()

            await _update_job(
                job_id=job_id,
                status="completed",
                result_payload={"response": JOBS_STATE[job_id]["result"]},
                error_message=None,
                acknowledged_at=JOBS_STATE[job_id].get("acknowledged_at"),
                started_at=start_time,
                completed_at=end_time,
                execution_time=execution_time,
            )

        except asyncio.TimeoutError:
            JOBS_STATE[job_id]["status"] = "timeout"
            JOBS_STATE[job_id]["error"] = "Processing timed out"
            logger.error("Timeout elaborazione job", extra={"job_id": job_id})
            await _update_job(
                job_id=job_id,
                status="timeout",
                error_message="Processing timed out",
                acknowledged_at=JOBS_STATE[job_id].get("acknowledged_at"),
                started_at=start_time,
                completed_at=_utcnow(),
            )
        except Exception as exc:  # pragma: no cover - protezione difensiva
            JOBS_STATE[job_id]["status"] = "failed"
            JOBS_STATE[job_id]["error"] = str(exc)
            logger.error("Errore in process_job: %s", exc, exc_info=True, extra={"job_id": job_id})
            await _update_job(
                job_id=job_id,
                status="failed",
                error_message=str(exc),
                acknowledged_at=JOBS_STATE[job_id].get("acknowledged_at"),
                started_at=start_time,
                completed_at=_utcnow(),
            )


async def process_jobs_from_queue():
    while True:
        job_id, payload = await JOB_QUEUE.get()
        await process_job(job_id, payload)
        JOB_QUEUE.task_done()
        logger.debug("Job %s completato, task rimosso dalla coda", job_id, extra={"job_id": job_id})


@app.post("/api/submit")
async def submit_job_endpoint(request: ImageRequest):
    logger.info("Payload ricevuto: %s", request.dict(), extra={"job_id": "N/A"})
    job_id = request.job_id or str(uuid.uuid4())
    acknowledged_at = _utcnow()
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": request.prompt,
        "images": [img.split(",")[1] if img.startswith("data:image") else img for img in request.images],
        "user_id": request.user_id,
    }

    JOBS_STATE[job_id] = {
        "status": "queued",
        "result": None,
        "error": None,
        "start_time": time.time(),
        "user_id": request.user_id,
        "acknowledged_at": acknowledged_at,
    }

    try:
        await _insert_job(job_id, request.prompt, None, payload)
        await _update_job(job_id=job_id, status="queued", acknowledged_at=acknowledged_at)
    except Exception as exc:
        logger.error("Impossibile salvare il job su DB: %s", exc, extra={"job_id": job_id})
        raise HTTPException(status_code=500, detail="Errore nella persistenza del job")

    await JOB_QUEUE.put((job_id, payload))
    logger.info(
        "Job queued con payload: %s", json.dumps(truncate_images(payload), indent=4), extra={"job_id": job_id}
    )
    return {"job_id": job_id, "status": "queued", "acknowledged_at": acknowledged_at.isoformat()}


@app.get("/api/result/{job_id}")
async def get_result(job_id: str):
    job_info = await _get_job(job_id)
    if not job_info:
        logger.warning("Job non trovato", extra={"job_id": job_id})
        raise HTTPException(status_code=404, detail="Job not found")
    logger.debug("Richiesta risultato: %s", json.dumps(job_info, default=str, indent=4), extra={"job_id": job_id})
    return jsonable_encoder(job_info)


@app.on_event("startup")
async def startup_event():
    _log_db_target()
    await _init_jobs_table()
    asyncio.create_task(process_jobs_from_queue())


if __name__ == "__main__":
    import uvicorn

    logger.info("Avvio del server OCR su porta 7860", extra={"job_id": "N/A"})
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "7860")))