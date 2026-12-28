"""Staff video replay. Only validated, complete worker responses can affect visits."""
import asyncio
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from tempfile import TemporaryFile
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, TypeAdapter

from .auth import check_site, current_user
from .db import get_conn, pool
from .decision import process_detection

router = APIRouter(prefix="/sites/{site_id}/video-jobs", tags=["Video testing"])
log = logging.getLogger(__name__)
WORKER = os.environ.get("VIDEO_WORKER_URL", "http://127.0.0.1:8090").rstrip("/")
MAX_BYTES = 200 * 1024 * 1024
MAX_PENDING = 3
RESULT_TTL = 30 * 60


class PlateRead(BaseModel):
    plate: str = Field(pattern=r"^[A-Z0-9]{4,12}$")
    best_conf: float = Field(ge=0, le=1)
    first_seen_s: float = Field(ge=0, le=300)
    votes: int = Field(ge=2)
    crop: str | None = Field(default=None, max_length=100_000, pattern=r"^[A-Za-z0-9+/]+=*$")


READS = TypeAdapter(list[PlateRead])


@dataclass
class VideoJob:
    site_id: UUID
    gate_id: UUID
    direction: str
    operator_id: UUID
    id: UUID = field(default_factory=uuid4)
    captured_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    status: str = "queued"
    progress: int = 0
    results: list = field(default_factory=list)
    error: str | None = None

    def public(self):
        return {"id": self.id, "gate_id": self.gate_id, "direction": self.direction,
                "status": self.status, "progress": self.progress,
                "results": self.results, "error": self.error}


class VideoError(Exception):
    """Message suitable for the operator."""


async def available():
    try:
        async with httpx.AsyncClient(timeout=4, trust_env=False) as client:
            return (await client.get(WORKER + "/health")).status_code == 200
    except httpx.HTTPError:
        return False


async def recognize(job, video):
    async def chunks():
        while chunk := await asyncio.to_thread(video.read, 512 * 1024):
            yield chunk

    async with httpx.AsyncClient(timeout=120, trust_env=False) as client:
        async with client.stream("POST", WORKER + "/recognize", content=chunks(),
                                 headers={"Content-Type": "application/octet-stream"}) as response:
            if response.status_code == 429:
                raise VideoError("The scanner is busy. Please try again shortly.")
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                event = json.loads(line)
                if event.get("error"):
                    raise VideoError(str(event["error"])[:250])
                if "reads" in event:
                    if len(event["reads"]) > 50:
                        raise VideoError("Too many vehicles. Split the video into shorter clips.")
                    return READS.validate_python(event["reads"])
                job.progress = max(job.progress, min(int(event["progress"]), 99))
    raise VideoError("The scanner disconnected. No decisions were recorded.")


def record(job, reads):
    # A clip represents one pass through one gate per plate, even if tracking
    # fragmented a vehicle into multiple reads. Keep the best crop for each.
    unique = {}
    for read in sorted(reads, key=lambda r: r.best_conf):
        unique[read.plate] = read
    results = []
    with pool.connection() as conn, conn.transaction():
        operator = conn.execute(
            """SELECT email FROM users WHERE id = %s AND site_id = %s
               AND role IN ('admin', 'security') FOR SHARE""",
            (job.operator_id, job.site_id)).fetchone()
        gate = conn.execute(
            "SELECT direction FROM gates WHERE id = %s AND site_id = %s FOR SHARE",
            (job.gate_id, job.site_id)).fetchone()
        if not operator or not gate or gate["direction"] != job.direction:
            raise VideoError("The account or gate changed. Check your access and try again.")
        # Stable lock ordering across multi-vehicle transactions.
        for plate in sorted(unique):
            read = unique[plate]
            result = process_detection(conn, job.site_id, job.gate_id, plate,
                                       read.best_conf, job.captured_at)
            if result.get("log_id"):
                conn.execute("""UPDATE access_logs SET operator_id = %s, operator_email = %s,
                                video_job_id = %s WHERE id = %s AND site_id = %s""",
                             (job.operator_id, operator["email"], job.id, result["log_id"], job.site_id))
            results.append({**result, "confidence": read.best_conf, "votes": read.votes,
                            "first_seen_s": read.first_seen_s, "crop": read.crop,
                            "captured_at": job.captured_at})
    return sorted(results, key=lambda r: r["first_seen_s"])


class VideoQueue:
    """One consumer for the single local API process. Never retain uploaded videos."""

    def __init__(self):
        self.jobs = {}
        self.pending = {}
        self.queue = asyncio.Queue()

    async def __aenter__(self):
        self.consumer = asyncio.create_task(self.run())
        return self

    async def __aexit__(self, *exc):
        self.consumer.cancel()
        try:
            await self.consumer
        except asyncio.CancelledError:
            pass
        while not self.queue.empty():
            _, video = self.queue.get_nowait()
            video.close()

    async def submit(self, request, site_id, gate_id, direction, operator_id):
        if operator_id in self.pending:
            raise HTTPException(409, "You already have a video in progress.")
        if len(self.pending) >= MAX_PENDING:
            raise HTTPException(429, "The video queue is full. Try again shortly.")
        self.pending[operator_id] = True
        video = None
        try:
            if not await available():
                raise HTTPException(503, "Video recognition is starting or unavailable. Try again shortly.")
            video = TemporaryFile()
            size = 0
            async with asyncio.timeout(120):
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise HTTPException(413, "Choose a video up to 200 MB.")
                    if chunk:
                        await asyncio.to_thread(video.write, chunk)
            if not size:
                raise HTTPException(400, "The video is empty.")
            video.seek(0)
            job = VideoJob(site_id, gate_id, direction, operator_id)
            self.jobs[job.id] = job
            self.queue.put_nowait((job, video))
            return job.public()
        except BaseException as exc:
            self.pending.pop(operator_id, None)
            if video:
                video.close()
            if isinstance(exc, TimeoutError):
                raise HTTPException(408, "Upload timed out. Try a shorter clip.") from exc
            raise

    async def run(self):
        while True:
            job, video = await self.queue.get()
            job.status = "processing"
            try:
                with video:
                    async with asyncio.timeout(1800):
                        reads = await recognize(job, video)
                job.results = await asyncio.to_thread(record, job, reads)
                job.progress = 100
                job.status = "completed"
            except VideoError as exc:
                job.error = str(exc)
                job.status = "failed"
            except (TimeoutError, httpx.HTTPError):
                job.error = "Video processing was interrupted. Try a shorter clip."
                job.status = "failed"
            except Exception:
                log.exception("Video job %s failed", job.id)
                job.error = "Unable to process the video. Check Decisions before retrying."
                job.status = "failed"
            finally:
                self.pending.pop(job.operator_id, None)
                self.queue.task_done()
                asyncio.get_running_loop().call_later(RESULT_TTL, self.jobs.pop, job.id, None)
                if len(self.jobs) > 24:
                    oldest = next(key for key, item in self.jobs.items()
                                  if item.status in ("completed", "failed"))
                    self.jobs.pop(oldest, None)


@router.get("/status")
async def status(site_id: UUID, user=Depends(current_user)):
    check_site(user, site_id, "admin", "security")
    return {"ready": await available()}


@router.post("", status_code=202)
async def upload(site_id: UUID, gate_id: UUID, request: Request,
                 user=Depends(current_user), conn=Depends(get_conn)):
    check_site(user, site_id, "admin", "security")
    content_type = request.headers.get("content-type", "").partition(";")[0].lower()
    if not (content_type.startswith("video/") or content_type == "application/octet-stream"):
        raise HTTPException(415, "Upload a video file.")
    if int(request.headers.get("content-length", "0")) > MAX_BYTES:
        raise HTTPException(413, "Choose a video up to 200 MB.")
    gate = await asyncio.to_thread(
        lambda: conn.execute("SELECT direction FROM gates WHERE id = %s AND site_id = %s",
                             (gate_id, site_id)).fetchone())
    if not gate:
        raise HTTPException(404, "Gate not found at this site.")
    return await request.app.state.videos.submit(request, site_id, gate_id, gate["direction"], user["id"])


@router.get("/{job_id}")
async def get_job(site_id: UUID, job_id: UUID, request: Request, user=Depends(current_user)):
    check_site(user, site_id, "admin", "security")
    job = request.app.state.videos.jobs.get(job_id)
    if not job or job.site_id != site_id or job.operator_id != user["id"]:
        raise HTTPException(404, "Video results expired or unavailable. Check Decisions before retrying.")
    return job.public()
