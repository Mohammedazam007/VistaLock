"""Frame inference shared by the local camera reader and dashboard video worker."""
from plate_utils import best_candidate_from_ocr_variants, is_valid_plate

ALLOWLIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def scan_frame(view, detector, reader, tracker, timestamp, det_conf=0.25, min_conf=0.30,
               max_det=300, max_crop_side=None):
    """Return bounding boxes for the preview and at most one OCR vote per box."""
    import cv2

    detection = detector.predict(
        view, imgsz=640, conf=det_conf, verbose=False, device="cpu", max_det=max_det,
    )[0]
    boxes = list(detection.boxes)
    coords = [box.xyxy[0].tolist() for box in boxes]
    tracks = tracker.assign(coords, timestamp)
    candidates = []
    for box, rect, track_id in zip(boxes, coords, tracks):
        x1, y1, x2, y2 = map(int, rect)
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(view.shape[1], x2), min(view.shape[0], y2)
        if x2 <= x1 or y2 <= y1:
            continue
        crop = view[y1:y2, x1:x2]
        # Bound the OCR input even if a detector box covers most of a UHD frame.
        if max_crop_side and max(crop.shape[:2]) > max_crop_side:
            scale = max_crop_side / max(crop.shape[:2])
            crop = cv2.resize(crop, (max(1, round(crop.shape[1] * scale)),
                                     max(1, round(crop.shape[0] * scale))), interpolation=cv2.INTER_AREA)

        pad_x = max(2, int(crop.shape[1] * 0.06))
        pad_y = max(2, int(crop.shape[0] * 0.12))
        padded = cv2.copyMakeBorder(crop, pad_y, pad_y, pad_x, pad_x, cv2.BORDER_REPLICATE)
        variants = []
        for scale in (2, 3):
            enlarged = cv2.resize(padded, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            variants.append(reader.readtext(
                enlarged, allowlist=ALLOWLIST, detail=1, paragraph=False,
            ))
        candidate = best_candidate_from_ocr_variants(variants, min_conf)
        if candidate is not None:
            plate, confidence = candidate
            if is_valid_plate(plate):
                candidates.append((track_id, plate, float(confidence), crop, float(box.conf[0])))
    return coords, candidates
