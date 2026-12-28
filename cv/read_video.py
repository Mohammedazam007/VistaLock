
"""VistaLock: YOLO plate detection + EasyOCR + frame voting."""

import argparse
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from recognition import scan_frame
from send_detections import DeliveryError, deliver
from voting import PlateBoxTracker, TrackVoteManager

DEFAULT_MODEL = str(Path(__file__).resolve().parent / "models" / "best.pt")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", default=os.getenv("CV_CAMERA_SOURCE"),
                        help="Video path, webcam index, or RTSP URL (defaults to CV_CAMERA_SOURCE)")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--every", type=int, default=5,
                        help="Process every Nth frame (default: 5)")
    parser.add_argument("--det-conf", type=float, default=0.25,
                        help="Minimum YOLO detection confidence")
    parser.add_argument("--min-conf", type=float, default=0.30,
                        help="Minimum OCR box confidence")
    parser.add_argument("--gap", type=float, default=2.0)
    parser.add_argument("--min-votes", type=int, default=2)
    parser.add_argument("--roi", help="Optional x,y,w,h region")
    parser.add_argument("--crops-dir", default="output/plate_crops")
    parser.add_argument("--out", default="output/reads.jsonl")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--send", action="store_true",
                        help="Send each finalized plate read to VistaLock immediately")
    parser.add_argument("--site-id", default=os.getenv("CV_SITE_ID", "11111111-1111-1111-1111-111111111111"))
    parser.add_argument("--gate-id", default=os.getenv("CV_GATE_ID"),
                        help="Gate UUID (required with --send; may be set as CV_GATE_ID)")
    parser.add_argument("--api-url", default=os.getenv("API_BASE_URL", "http://localhost:8000"))
    parser.add_argument("--api-key", default=os.getenv("CV_API_KEY", ""), help=argparse.SUPPRESS)
    parser.add_argument("--capture-start", help="Timezone-aware source start time; required when sending a file")
    parser.add_argument("--send-timeout", type=float, default=15)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--reconnect-delay", type=float, default=2,
                        help="Seconds between attempts to reopen a live camera source")
    args = parser.parse_args()

    if not args.source:
        parser.error("provide a video/webcam/RTSP source or set CV_CAMERA_SOURCE in the project .env")
    if args.every < 1:
        parser.error("--every must be at least 1")
    if args.min_votes < 1:
        parser.error("--min-votes must be at least 1")
    if not math.isfinite(args.gap) or args.gap <= 0:
        parser.error("--gap must be positive")
    if not math.isfinite(args.reconnect_delay) or args.reconnect_delay <= 0:
        parser.error("--reconnect-delay must be positive")
    if not 0 <= args.det_conf <= 1 or not 0 <= args.min_conf <= 1:
        parser.error("Confidence thresholds must be between 0 and 1")
    args.live = args.source.isdigit() or bool(re.match(r"^rtsps?://", args.source, re.I))
    if args.send:
        if not args.gate_id:
            parser.error("--send requires --gate-id or CV_GATE_ID")
        try:
            args.site_id = str(UUID(args.site_id))
            args.gate_id = str(UUID(args.gate_id))
        except ValueError:
            parser.error("--site-id and --gate-id must be valid UUIDs")
        args.api_key = args.api_key.strip()
        if not args.api_key:
            parser.error("--send requires CV_API_KEY in the project .env file")
        if not math.isfinite(args.send_timeout) or args.send_timeout <= 0 or args.retries < 0:
            parser.error("--send-timeout must be positive and --retries cannot be negative")
        if args.capture_start:
            try:
                args.capture_start = datetime.fromisoformat(args.capture_start)
                if args.capture_start.tzinfo is None or args.capture_start.utcoffset() is None:
                    raise ValueError
            except ValueError:
                parser.error("--capture-start must be an ISO timestamp with a timezone offset")
        elif not args.live:
            parser.error("--send with a video file requires --capture-start with a timezone offset")

    return args


def save_read(args, record):
    """Record the outcome even if delivery is interrupted. Return whether delivery succeeded."""
    try:
        if args.send:
            record["sent"] = False
            record["site_id"] = args.site_id
            record["gate_id"] = args.gate_id
            record["captured_at"] = (args.capture_start + timedelta(seconds=record["first_seen_s"])).isoformat()
            if record["image"]:
                record["image"] = os.path.abspath(record["image"])
            payload = {k: record[k] for k in ("site_id", "gate_id", "plate", "captured_at", "image")}
            payload["confidence"] = record["best_conf"]
            response = deliver(args.api_url, args.api_key, payload, args.send_timeout, args.retries)
            record["sent"] = True
            record["decision"] = response["decision"]
            record["reason"] = response["reason"]
            print(f"  VistaLock: {response['decision']} ({response['reason']})")
    except DeliveryError as exc:
        print(f"  ERROR: Could not send {record['plate']}: {exc}", file=sys.stderr)
        record["send_error"] = str(exc)
        return False
    finally:
        with open(args.out, "a", encoding="utf-8") as file:
            file.write(json.dumps(record) + "\n")
    return True


def main():
    args = parse_args()
    source = int(args.source) if args.source.isdigit() else args.source

    roi = None
    if args.roi:
        try:
            roi = tuple(int(v.strip()) for v in args.roi.split(","))
            if len(roi) != 4 or roi[2] <= 0 or roi[3] <= 0:
                raise ValueError
        except ValueError:
            sys.exit("--roi must be x,y,w,h with positive width and height")

    # Keep --help, CLI validation and unit tests independent of the ML runtime.
    import cv2
    import easyocr
    from ultralytics import YOLO

    detector = YOLO(args.model)
    reader = easyocr.Reader(["en"], gpu=False, verbose=False)

    def open_capture():
        while True:
            capture = cv2.VideoCapture(source)
            if capture.isOpened():
                return capture
            capture.release()
            if not args.live:
                sys.exit(f"Cannot open source: {args.source}")
            print(f"Camera source unavailable; retrying in {args.reconnect_delay:g}s", file=sys.stderr)
            time.sleep(args.reconnect_delay)

    cap = open_capture()
    if args.send and args.live and args.capture_start is None:
        args.capture_start = datetime.now(timezone.utc)
    if args.send:
        print(f"Sending detections to {args.api_url} for gate {args.gate_id}")
        print(f"Capture start: {args.capture_start.isoformat()}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if not math.isfinite(fps) or fps <= 0:
        fps = 25.0

    os.makedirs(args.crops_dir, exist_ok=True)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)

    voter = TrackVoteManager(gap=args.gap, min_votes=args.min_votes, live=args.live)
    box_tracker = PlateBoxTracker(max_age=args.gap if args.live else 1.0)
    best_frame = {}
    finalized = 0
    frame_idx = 0
    ocr_frames = 0
    monotonic_start = time.monotonic()
    run_id = time.time_ns()
    send_errors = 0

    # Preserve the previous run, including reads awaiting replay after an outage.
    output = Path(args.out)
    if output.is_file() and output.stat().st_size:
        if output.suffix.lower() != ".jsonl":
            sys.exit("Refusing to overwrite a non-JSONL result file. Choose a new --out path.")
        previous = output.with_name(f"{output.stem}-{run_id}.jsonl")
        output.rename(previous)
        print(f"Previous results: {previous}")
    output.touch()

    def emit(voted):
        nonlocal send_errors, finalized
        if voted is None:
            return

        track_id = voted.track_id
        best = best_frame.pop((track_id, voted.plate), None)
        image_path = None

        if best is not None:
            _, crop = best
            image_path = os.path.join(
                args.crops_dir,
                f"{voted.plate}_{run_id}_{track_id}_{int(voted.first_seen * 1000)}.jpg",
            )
            try:
                saved = cv2.imwrite(image_path, crop)
            except cv2.error:
                saved = False
            if not saved:
                print("Warning: could not save plate crop", file=sys.stderr)
                image_path = None

        record = {
            "plate": voted.plate,
            "track_id": track_id,
            "votes": voted.votes,
            "reads": voted.n_reads,
            "share": voted.share,
            "first_seen_s": round(voted.first_seen, 6),
            "last_seen_s": round(voted.last_seen, 6),
            "best_conf": voted.best_conf,
            "image": image_path,
        }
        finalized += 1
        print("PLATE", json.dumps(record))
        if not save_read(args, record):
            send_errors += 1

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                if not args.live:
                    if frame_idx == 0:
                        sys.exit("The video opened, but no frames could be decoded.")
                    break
                cap.release()
                for voted in voter.flush():
                    emit(voted)
                best_frame.clear()
                box_tracker = PlateBoxTracker(max_age=args.gap)
                print(f"Camera stream interrupted; reconnecting in {args.reconnect_delay:g}s", file=sys.stderr)
                time.sleep(args.reconnect_delay)
                cap = open_capture()
                continue

            timestamp = time.monotonic() - monotonic_start if args.live else frame_idx / fps
            view = frame

            if roi:
                x, y, w, h = roi
                x1, y1 = max(0, x), max(0, y)
                x2, y2 = min(frame.shape[1], x + w), min(frame.shape[0], y + h)
                if x1 >= x2 or y1 >= y2:
                    raise ValueError("ROI lies outside the video frame")
                view = frame[y1:y2, x1:x2]

            for voted in voter.tick(timestamp):
                emit(voted)
            # Rejected and losing hypotheses must not retain images on a 24/7 stream.
            for key in list(best_frame):
                if not voter.needs_crop(*key):
                    del best_frame[key]

            if frame_idx % args.every == 0:
                boxes, candidates = scan_frame(
                    view, detector, reader, box_tracker, timestamp, args.det_conf, args.min_conf,
                )
                ocr_frames += 1
                for track_id, plate, confidence, crop, detector_conf in candidates:
                    if args.verbose:
                        print(
                            f"  t={timestamp:6.2f}s "
                            f"plate={plate} OCR={confidence:.2f} "
                            f"YOLO={detector_conf:.2f}"
                        )

                    crop_key = (track_id, plate)
                    previous = best_frame.get(crop_key)
                    if previous is None or confidence > previous[0]:
                        best_frame[crop_key] = (confidence, crop.copy())

                    for voted in voter.add(int(track_id), plate, float(confidence), timestamp):
                        emit(voted)

            if args.show:
                preview = view.copy()
                for box in boxes if frame_idx % args.every == 0 else []:
                    x1, y1, x2, y2 = map(int, box)
                    cv2.rectangle(preview, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.imshow("VistaLock - YOLO plate detection", preview)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

            frame_idx += 1

    except KeyboardInterrupt:
        print("Stopping reader and saving completed votes.", file=sys.stderr)
    finally:
        cap.release()
        if args.show:
            cv2.destroyAllWindows()

    for voted in voter.flush():
        emit(voted)

    elapsed = time.monotonic() - monotonic_start
    print(
        f"\n{finalized} vehicle(s) finalized | {frame_idx} frames, "
        f"{ocr_frames} sampled | {elapsed:.1f}s total"
    )
    print(f"Results: {args.out}")
    if args.send:
        print(f"VistaLock send failures: {send_errors}")
    if send_errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
