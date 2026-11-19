"""Upload voted plate reads from read_video.py to the VistaLock API."""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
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
                plate = re.sub(r"[^A-Z0-9]", "", str(record["plate"]).upper())
                if not 4 <= len(plate) <= 12:
                    raise ValueError("plate must contain 4–12 letters/digits")
                offset = float(record["first_seen_s"])
                confidence = float(record["best_conf"])
                if offset < 0:
                    raise ValueError("first_seen_s cannot be negative")
                if not 0 <= confidence <= 1:
                    raise ValueError("best_conf must be between 0 and 1")
                payloads.append({
                    "site_id": site_id,
                    "gate_id": gate_id,
                    "plate": plate,
                    "confidence": confidence,
                    "captured_at": (video_start + timedelta(seconds=offset)).isoformat(),
                    "image": record.get("image"),
                })
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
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
        return json.loads(response.read().decode("utf-8"))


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
        if args.timeout <= 0 or args.retries < 0:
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
        for attempt in range(args.retries + 1):
            try:
                result = post_detection(args.api_url, api_key, payload, args.timeout)
                sent += 1
                print(f"{number}/{len(payloads)} {payload['plate']}: {result['decision']} ({result['reason']})")
                break
            except HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")
                raise SystemExit(f"API rejected record {number} (HTTP {exc.code}): {detail}") from None
            except (URLError, TimeoutError, OSError) as exc:
                if attempt >= args.retries:
                    raise SystemExit(f"Could not send record {number} after {attempt + 1} attempt(s): {exc}") from None
                time.sleep(min(2 ** attempt, 4))
    print(f"Uploaded {sent} detection(s) to {args.api_url.rstrip('/')}/detections")


if __name__ == "__main__":
    main()
