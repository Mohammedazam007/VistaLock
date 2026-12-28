"""Exercise upload boundaries, video decoding policy and job isolation without ML models."""
from contextlib import nullcontext
from io import BytesIO
import json
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

import worker


@pytest.mark.parametrize("data,kind", [
    (b"xxxxftyp", "mov"),
    (b"xxxxmoov", "mov"),
    (b"RIFFxxxxAVI ", "avi"),
    (b"\x1a\x45\xdf\xa3", "matroska"),
])
def test_only_supported_file_types_are_probed(data, kind):
    file = BytesIO(data)
    assert worker.container_format(file) == kind
    assert file.tell() == 0
    with pytest.raises(worker.VideoError):
        worker.container_format(BytesIO(b"#EXTM3U\n"))


def test_limits_cleanup_and_reuse(monkeypatch):
    loaded, uploaded = [], []
    monkeypatch.setattr(worker, "load_models", lambda: loaded.append(1) or object())
    monkeypatch.setattr(worker, "MAX_BYTES", 16)

    def analyze(file, models):
        uploaded.append(file)
        worker.container_format(file)
        assert file.read() == b"xxxxftyp"
        yield {"progress": 100}
        yield {"reads": []}

    monkeypatch.setattr(worker, "analyze", analyze)
    with TestClient(worker.app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.post("/recognize", content=b"").status_code == 400
        assert client.post("/recognize", content=b"x" * 17).status_code == 413
        error = client.post("/recognize", content=b"bad upload")
        assert "error" in error.json()
        response = client.post("/recognize", content=b"xxxxftyp")
        assert response.headers["content-type"].startswith("application/x-ndjson")
        assert [json.loads(line) for line in response.iter_lines()] == [
            {"progress": 100}, {"reads": []},
        ]
        assert all(file.closed for file in uploaded)
        assert loaded == [1]


@pytest.fixture
def media(monkeypatch):
    stream = SimpleNamespace(
        frames=3, average_rate=10, codec_context=SimpleNamespace(width=1280, height=720),
    )
    frames = [SimpleNamespace(time=i / 10, width=1280, height=720, rotation=0,
                              to_ndarray=lambda **kwargs: None) for i in range(3)]
    clip = SimpleNamespace(duration=300000, streams=SimpleNamespace(video=[stream]),
                           decode=lambda _: iter(frames))

    def open_media(file, format, options):
        assert format == "mov"
        assert options["protocol_whitelist"] == "pipe"
        assert options["enable_drefs"] == "0"
        return nullcontext(clip)

    monkeypatch.setitem(sys.modules, "av", SimpleNamespace(open=open_media, time_base=1000000))
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace())
    return clip


def test_frame_voting_and_crops(media, monkeypatch):
    def scan(view, detector, reader, tracker, ts, **kwargs):
        return [], [(1, "AP9AX6044", 0.7 + ts, f"crop{ts}", 0.8)]

    monkeypatch.setattr(worker, "scan_frame", scan)
    monkeypatch.setattr(worker, "thumbnail", lambda crop: crop)
    events = list(worker.analyze(BytesIO(b"xxxxftyp"), (None, None)))
    assert [e["progress"] for e in events[:-1]] == [33, 66, 99, 100]
    assert events[-1] == {"reads": [
        {"plate": "AP9AX6044", "best_conf": 0.9, "first_seen_s": 0, "votes": 3, "crop": "crop0.2"},
    ]}


def test_reject_large_or_unreadable_uploads(media):
    def result():
        return json.loads(next(worker.events(BytesIO(b"xxxxftyp"), (None, None))))

    media.duration = 301000000
    assert result() == {"error": worker.LIMIT_ERROR}
    media.duration = 0
    media.streams.video[0].frames = worker.MAX_FRAMES + 1
    assert result() == {"error": worker.LIMIT_ERROR}
    media.streams.video[0].frames = 0
    media.streams.video[0].codec_context.width = 5000
    assert "3840" in result()["error"]
    media.streams.video.clear()
    assert "no video track" in result()["error"]
