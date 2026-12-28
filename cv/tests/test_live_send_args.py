import sys
from datetime import datetime

import pytest

from read_video import parse_args


DEMO_GATE = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"


def test_live_source_can_send_without_manual_start_time(monkeypatch):
    monkeypatch.setenv("CV_API_KEY", "test-key")
    monkeypatch.setattr(sys, "argv", ["read_video.py", "0", "--send", "--gate-id", DEMO_GATE])

    args = parse_args()

    assert args.send is True
    assert args.gate_id == DEMO_GATE
    assert args.capture_start is None


def test_camera_source_can_be_loaded_from_the_local_environment(monkeypatch):
    monkeypatch.setenv("CV_API_KEY", "test-key")
    monkeypatch.setenv("CV_CAMERA_SOURCE", "rtsp://camera.local/stream")
    monkeypatch.setattr(sys, "argv", ["read_video.py", "--send", "--gate-id", DEMO_GATE])

    args = parse_args()

    assert args.source == "rtsp://camera.local/stream"
    assert args.capture_start is None


def test_file_send_requires_timezone_aware_capture_start(monkeypatch):
    monkeypatch.setenv("CV_API_KEY", "test-key")
    monkeypatch.setattr(sys, "argv", ["read_video.py", "video.mp4", "--send", "--gate-id", DEMO_GATE])

    with pytest.raises(SystemExit):
        parse_args()


def test_file_send_accepts_timezone_aware_capture_start(monkeypatch):
    monkeypatch.setenv("CV_API_KEY", "test-key")
    monkeypatch.setattr(sys, "argv", [
        "read_video.py", "video.mp4", "--send", "--gate-id", DEMO_GATE,
        "--capture-start", "2026-11-19T10:00:00+05:30",
    ])

    args = parse_args()

    assert args.capture_start == datetime.fromisoformat("2026-11-19T10:00:00+05:30")


@pytest.mark.parametrize("option,value", [
    ("--gap", "0"), ("--gap", "nan"), ("--reconnect-delay", "inf"),
    ("--send-timeout", "nan"), ("--send-timeout", "-1"), ("--retries", "-1"),
])
def test_bad_timing_args_are_rejected(monkeypatch, option, value):
    monkeypatch.setenv("CV_API_KEY", "test-key")
    monkeypatch.setattr(sys, "argv", ["read_video.py", "0", "--send", "--gate-id", DEMO_GATE, option, value])
    with pytest.raises(SystemExit):
        parse_args()
