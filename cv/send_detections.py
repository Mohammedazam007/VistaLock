"""Upload voted plate reads from read_video.py to the VistaLock API."""

import argparse
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timedelta
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def build_payloads(input_path, site_id, gate_id, video_start):
    payloads = []
    errors = []
    with input_path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise ValueError("expected a JSON object")
                if record.get("sent") is True:
                    continue
                if not isinstance(record["plate"], str):
                    raise ValueError("plate must be a string")
                plate = re.sub(r"[^A-Z0-9]", "", record["plate"].upper())
                if not 4 <= len(plate) <= 12:
                    raise ValueError("plate must contain 4–12 letters/digits")
                offset = float(record["first_seen_s"])
                confidence = float(record["best_conf"])
                if not math.isfinite(offset) or offset < 0:
                    raise ValueError("first_seen_s must be finite and nonnegative")
                if not 0 <= confidence <= 1:
                    raise ValueError("best_conf must be between 0 and 1")
                if record.get("image") is not None and not isinstance(record["image"], str):
                    raise ValueError("image must be a path or null")
                if record.get("site_id", site_id) != site_id or record.get("gate_id", gate_id) != gate_id:
                    raise ValueError("site or gate does not match the original capture")
                captured_at = video_start + timedelta(seconds=offset)
                if "captured_at" in record and datetime.fromisoformat(record["captured_at"]) != captured_at:
                    raise ValueError("--video-start does not match the original capture")
                payloads.append({
                    "site_id": site_id,
                    "gate_id": gate_id,
                    "plate": plate,
                    "confidence": confidence,
                    "captured_at": captured_at.isoformat(),
                    "image": record.get("image"),
                })
            except (KeyError, OverflowError, TypeError, ValueError) as exc:
                errors.append(f"line {line_number}: {exc}")
    return payloads, errors


def post_detection(api_url, api_key, payload, timeout):
    request = Request(
        api_url.rstrip("/") + "/detections",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-API-Key": api_key},
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        result = json.loads(response.read().decode("utf-8"))
        if (not isinstance(result, dict) or result.get("decision") not in ("allow", "deny", "flag", "ignore")
                or not result.get("reason")):
            raise ValueError("Invalid detection response from API")
        return result


class DeliveryError(Exception):
    """The API did not confirm a decision for this detection."""


def deliver(api_url, api_key, payload, timeout, retries):
    """Retry temporary failures with the same capture timestamp for API deduplication."""
    for attempt in range(retries + 1):
        try:
            return post_detection(api_url, api_key, payload, timeout)
        except HTTPError as exc:
            exc.close()
            error = f"HTTP {exc.code}: {exc.reason}"
            if exc.code not in {408, 429, 500, 502, 503, 504}:
                raise DeliveryError(error) from exc
        except (OSError, HTTPException, ValueError) as exc:
            error = str(exc)
        if attempt == retries:
            raise DeliveryError(f"{error} after {attempt + 1} attempt(s)")
        time.sleep(2 ** min(attempt, 2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="output/reads.jsonl", help="JSONL output from read_video.py")
    parser.add_argument("--site-id", default=os.getenv("CV_SITE_ID", "11111111-1111-1111-1111-111111111111"))
    parser.add_argument("--gate-id", help="Gate UUID; defaults to the selected demo gate")
    parser.add_argument("--gate", choices=("entry", "exit"), default="entry")
    parser.add_argument("--video-start", required=True,
                        help="Timezone-aware video start, e.g. 2026-10-24T21:28:36+05:30")
    parser.add_argument("--api-url", default=os.getenv("API_BASE_URL", "http://localhost:8000"))
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--dry-run", action="store_true", help="Validate and print records without sending")
    args = parser.parse_args()

    try:
        site_id = str(UUID(args.site_id))
        default_gates = {
            "entry": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            "exit": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
        }
        gate_id = str(UUID(args.gate_id)) if args.gate_id else default_gates[args.gate]
        video_start = datetime.fromisoformat(args.video_start)
        if video_start.tzinfo is None or video_start.utcoffset() is None:
            raise ValueError("--video-start must include a timezone offset")
        if not math.isfinite(args.timeout) or args.timeout <= 0 or args.retries < 0:
            raise ValueError("timeout must be positive and retries cannot be negative")
    except ValueError as exc:
        parser.error(str(exc))

    input_path = Path(args.input)
    if not input_path.is_absolute():
        input_path = Path.cwd() / input_path
    if not input_path.is_file():
        parser.error(f"results file not found: {input_path}")

    payloads, errors = build_payloads(input_path, site_id, gate_id, video_start)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(f"Validation failed; no requests sent ({len(errors)} invalid record(s)).")
    if not payloads:
        raise SystemExit("No valid records found; no requests sent.")

    if args.dry_run:
        print(f"Validated {len(payloads)} record(s); dry run, no requests sent.")
        for payload in payloads:
            print(json.dumps(payload))
        return

    api_key = os.getenv("CV_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ERROR: CV_API_KEY is missing from the project .env file.")

    sent = 0
    for number, payload in enumerate(payloads, 1):
        try:
            result = deliver(args.api_url, api_key, payload, args.timeout, args.retries)
        except DeliveryError as exc:
            raise SystemExit(f"Could not send record {number}: {exc}") from None
        sent += 1
        print(f"{number}/{len(payloads)} {payload['plate']}: {result['decision']} ({result['reason']})")
    print(f"Uploaded {sent} detection(s) to {args.api_url.rstrip('/')}/detections")


if __name__ == "__main__":
    main()
