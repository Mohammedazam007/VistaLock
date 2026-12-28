import json
from datetime import datetime, timezone
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

import read_video
import send_detections
from send_detections import DeliveryError, build_payloads, deliver


def test_build_payloads_skips_reads_already_sent_by_live_reader(tmp_path):
    result_file = tmp_path / "reads.jsonl"
    common = {
        "plate": "TS09AB1234",
        "first_seen_s": 2.5,
        "best_conf": 0.91,
        "image": None,
    }
    result_file.write_text(
        "\n".join([
            json.dumps({**common, "sent": True}),
            json.dumps({**common, "sent": False}),
        ]),
        encoding="utf-8",
    )

    payloads, errors = build_payloads(
        result_file,
        "11111111-1111-1111-1111-111111111111",
        "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        datetime(2026, 11, 19, 10, tzinfo=timezone.utc),
    )

    assert errors == []
    assert len(payloads) == 1
    assert payloads[0]["captured_at"] == "2026-11-19T10:00:02.500000+00:00"


def test_invalid_records_fail_validation_without_crashing(tmp_path):
    path = tmp_path / "input.jsonl"
    valid = dict(plate="TS09AB1234", first_seen_s=3, best_conf=0.9)
    records = [None, [], {**valid, "plate": None}, {**valid, "first_seen_s": "inf"},
               {**valid, "first_seen_s": 10**20}, {**valid, "image": {}}, valid]
    path.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    payloads, errors = build_payloads(path, "site", "gate", datetime.now(timezone.utc))
    assert len(payloads) == 1
    assert len(errors) == 6


def test_temporary_failure_retries_but_bad_key_stops(monkeypatch):
    replies = [HTTPError("", 503, "Unavailable", None, None), TimeoutError(),
               {"decision": "allow", "reason": "resident"}, HTTPError("", 401, "Bad key", None, None)]
    waits = []

    def post(*args):
        response = replies.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(send_detections, "post_detection", post)
    monkeypatch.setattr(send_detections.time, "sleep", waits.append)
    assert deliver("", "key", {}, 1, 2)["decision"] == "allow"
    with pytest.raises(DeliveryError, match="401"):
        deliver("", "key", {}, 1, 2)
    assert waits == [1, 2]


@pytest.mark.parametrize("failure", [DeliveryError("Timeout"), KeyboardInterrupt()])
def test_interrupted_reader_keeps_exact_replay_payload(monkeypatch, tmp_path, failure):
    args = SimpleNamespace(
        out=tmp_path / "reads.jsonl", send=True, api_url="", api_key="test",
        send_timeout=1, retries=0, site_id="site", gate_id="entry",
        capture_start=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    record = dict(plate="TS09AB1234", first_seen_s=0.123456, best_conf=0.85, image="crop.jpg")
    attempted = []

    def fail(url, key, payload, timeout, retries):
        attempted.append(payload)
        raise failure

    monkeypatch.setattr(read_video, "deliver", fail)
    if isinstance(failure, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            read_video.save_read(args, record)
    else:
        assert not read_video.save_read(args, record)
    assert build_payloads(args.out, "site", "entry", args.capture_start) == (attempted, [])
    assert build_payloads(args.out, "site", "exit", args.capture_start)[1]
    assert build_payloads(args.out, "site", "entry", args.capture_start.replace(hour=1))[1]


def test_stale_detection_is_acknowledged_without_retry(monkeypatch):
    from io import BytesIO

    def ignored(*args, **kwargs):
        return BytesIO(b'{"decision":"ignore","reason":"out_of_order"}')

    monkeypatch.setattr(send_detections, "urlopen", ignored)
    response = deliver("http://localhost:8000", "key", {}, 1, 0)
    assert response["decision"] == "ignore"
