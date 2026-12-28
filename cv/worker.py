"""Private, stateless video recognition worker. Only the API makes access decisions."""
import asyncio
import base64
from contextlib import asynccontextmanager
import json
import logging
import math
import os
from pathlib import Path
from tempfile import TemporaryFile
import time

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse

from recognition import scan_frame
from voting import PlateBoxTracker, TrackVoteManager


ROOT = Path(__file__).resolve().parent
MAX_BYTES = 200 * 1024 * 1024
MAX_SECONDS = 300
MAX_FRAMES = 18_000
MAX_READS = 50
DECODE_ERROR = "Cannot decode this video. Try an MP4 with H.264 video."
LIMIT_ERROR = "Use a video up to 5 minutes and 18,000 frames."
log = logging.getLogger("vistalock.video")


class VideoError(ValueError):
    """A user-facing media error, without filenames or decoder details."""


def load_models():
    import cv2
    import easyocr
    import torch
    from ultralytics import YOLO

    torch.set_num_threads(min(4, os.cpu_count() or 1))
    cv2.setNumThreads(1)
    detector = YOLO(str(ROOT / "models" / "best.pt"))
    # Docker bundles or mounts weights. Local runs use EasyOCR's normal cache.
    ocr = ROOT / "ocr"
    reader = easyocr.Reader(["en"], gpu=False, verbose=False, download_enabled=False,
                            model_storage_directory=str(ocr) if ocr.is_dir() else None)
    return detector, reader


@asynccontextmanager
async def lifespan(app):
    app.state.models = load_models()
    app.state.busy = asyncio.Lock()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health")
async def health():
    return {"status": "ok"}


def container_format(file):
    """Select a demuxer from file magic, never a user-supplied name or URL."""
    header = file.read(12)
    file.seek(0)
    if header[4:8] in {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"}:
        return "mov"
    if header.startswith(b"RIFF") and header[8:12] == b"AVI ":
        return "avi"
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return "matroska"
    raise VideoError("Choose a valid MP4, MOV, AVI, MKV or WebM file.")


def check_dimensions(width, height):
    if min(width, height) < 1 or max(width, height) > 3840 or min(width, height) > 2160:
        raise VideoError("Use video up to 3840 × 2160 pixels, landscape or portrait.")


def thumbnail(crop):
    import cv2

    h, w = crop.shape[:2]
    scale = min(1, 240 / w, 120 / h)
    if scale < 1:
        crop = cv2.resize(crop, (max(1, round(w * scale)), max(1, round(h * scale))),
                          interpolation=cv2.INTER_AREA)
    ok, jpg = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return base64.b64encode(jpg).decode("ascii") if ok else None


def analyze(file, models):
    """Emit progress while decoding. Publish results only once the whole clip succeeds."""
    import av
    import numpy as np

    detector, reader = models
    tracker = PlateBoxTracker()
    voter = TrackVoteManager()
    crops = {}
    reads = []

    def collect(votes):
        for vote in votes:
            if len(reads) >= MAX_READS:
                raise VideoError("More than 50 vehicles found. Split this recording into shorter clips.")
            best = crops.pop((vote.track_id, vote.plate), None)
            reads.append({
                "plate": vote.plate, "best_conf": vote.best_conf, "votes": vote.votes,
                "first_seen_s": round(vote.first_seen, 6), "crop": best[1] if best else None,
            })

    # PyAV reads bytes from a seekable temporary file. Never probe for playlists,
    # permit external data references, or let the demuxer open filesystem/network URLs.
    with av.open(file, format=container_format(file), options={
        "protocol_whitelist": "pipe", "enable_drefs": "0", "max_pixels": str(3840 * 2160),
    }) as media:
        if not media.streams.video:
            raise VideoError("The file has no video track.")
        stream = media.streams.video[0]
        codec = stream.codec_context
        check_dimensions(codec.width, codec.height)
        codec.thread_count = 2
        duration = (media.duration or 0) / av.time_base
        if duration > MAX_SECONDS or stream.frames > MAX_FRAMES:
            raise VideoError(LIMIT_ERROR)
        fps = float(stream.average_rate or 30)
        if fps <= 0 or not math.isfinite(fps):
            fps = 30
        expected = stream.frames or duration * fps
        # Aim for ten samples per second on short clips, decreasing to four
        # on five-minute recordings to bound CPU time on a laptop.
        every = max(1, min(6, round(fps / 10)), min(15, math.ceil(expected / 1200)))
        estimate = expected or MAX_FRAMES
        start = None
        previous = -1
        last_update = 0
        count = 0
        for count, frame in enumerate(media.decode(stream), 1):
            check_dimensions(frame.width, frame.height)
            if start is None:
                start = frame.time or 0
            ts = max(0.0, frame.time - start) if frame.time is not None else (count - 1) / fps
            if count > MAX_FRAMES or ts >= MAX_SECONDS:
                raise VideoError(LIMIT_ERROR)
            if (count - 1) % every:
                continue
            collect(voter.tick(ts))
            for key in list(crops):
                if not voter.needs_crop(*key):
                    del crops[key]
            view = frame.to_ndarray(format="bgr24")
            if frame.rotation:
                view = np.rot90(view, round(frame.rotation / 90)).copy()
            _, candidates = scan_frame(view, detector, reader, tracker, ts,
                                       max_det=12, max_crop_side=320)
            for track, plate, confidence, crop, _ in candidates:
                key = (track, plate)
                if key not in crops or confidence > crops[key][0]:
                    crops[key] = (confidence, thumbnail(crop))
                collect(voter.add(track, plate, confidence, ts))
            progress = min(99, int(count * 100 / estimate))
            if progress > previous or time.monotonic() - last_update >= 5:
                yield {"progress": progress}
                previous, last_update = progress, time.monotonic()
        if not count:
            raise VideoError(DECODE_ERROR)
        collect(voter.flush())
    yield {"progress": 100}
    yield {"reads": sorted(reads, key=lambda read: read["first_seen_s"])}


def events(file, models):
    try:
        for event in analyze(file, models):
            yield json.dumps(event, allow_nan=False) + "\n"
    except VideoError as exc:
        yield json.dumps({"error": str(exc)}) + "\n"
    except Exception:
        log.exception("Video recognition failed")
        yield json.dumps({"error": DECODE_ERROR}) + "\n"


async def job(request: Request):
    # Request-scoped cleanup also covers upload failure and client disconnect.
    lock = request.app.state.busy
    if lock.locked():
        raise HTTPException(429, "Another video is processing. Please try again shortly.")
    async with lock:
        with TemporaryFile() as file:
            size = 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, "Videos must be no larger than 200 MiB.")
                if chunk:
                    await asyncio.to_thread(file.write, chunk)
            if not size:
                raise HTTPException(400, "The video file is empty.")
            file.seek(0)
            yield file


@app.post("/recognize")
async def recognize(request: Request, file=Depends(job)):
    return StreamingResponse(events(file, request.app.state.models),
                             media_type="application/x-ndjson")
