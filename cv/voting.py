"""Frame voting: one blurry frame must not produce a wrong plate.
 
Each tracked box has its own votes. A session ends when no read has arrived for
`gap` seconds. The plate with the most confidence-weighted votes wins.
"""
from dataclasses import dataclass, replace
 
 
@dataclass
class VotedPlate:
    plate: str
    votes: int          # reads that agreed with the winner
    n_reads: int        # all reads in the session
    share: float        # winner's weight / total weight (0..1)
    first_seen: float
    last_seen: float
    best_conf: float
    track_id: int | None = None
 
 
class PlateVoter:
    def __init__(self, gap: float = 2.0, min_votes: int = 2, min_share: float = 0.5,
                 fuzzy_variants: bool = False, live: bool = False):
        self.gap = gap
        self.min_votes = min_votes
        self.min_share = min_share
        self.fuzzy_variants = fuzzy_variants
        self.live = live
        self._reset()

    def _reset(self):
        # A stationary car may stay in view all day. Keep totals, not every frame.
        self._weight = {}
        self._count = {}
        self._best = {}
        self._first_seen = self._last_seen = None
        self.reported = False

    @property
    def plates(self):
        return self._weight.keys()
 
    def add(self, plate: str, conf: float, ts: float):
        """Emit at most once per session, even if a car stops in view of a live camera."""
        finished = self.tick(ts)
        self._last_seen = ts
        if self.reported:
            return None
        if self._first_seen is None:
            self._first_seen = ts
        self._weight[plate] = self._weight.get(plate, 0.0) + conf
        self._count[plate] = self._count.get(plate, 0) + 1
        self._best[plate] = max(self._best.get(plate, 0.0), conf)
        if self.live and ts - self._first_seen >= self.gap:
            # Don't wait for a vehicle at a closed barrier to leave before checking access.
            # Early reports require at least three exact reads with a strong majority.
            if (self._count[plate] >= max(self.min_votes, 3)
                    and self._weight[plate] >= 0.80 * sum(self._weight.values())):
                finished = self._consensus()
                self.reported = finished is not None
        return finished
 
    def tick(self, ts: float):
        """Call with the current time on every frame so sessions close even with no reads."""
        if self._last_seen is not None and ts - self._last_seen > self.gap:
            return self._finalize()
        return None
 
    def flush(self):
        return self._finalize() if self._weight else None
 
    def _finalize(self):
        result = None if self.reported else self._consensus()
        self._reset()
        return result

    def _consensus(self):
        weight, count, best = self._weight, self._count, self._best
        first, last = self._first_seen, self._last_seen
        total = sum(weight.values())
        if total <= 0:
            return None
        winner = max(weight, key=lambda p: (weight[p], count[p]))
        similar = {
            plate for plate in weight
            if self.fuzzy_variants and TrackVoteManager._same_plate_hypothesis(plate, winner)
        }
        similar.add(winner)
        cluster_weight = sum(weight[plate] for plate in similar)
        share = cluster_weight / total
        if count[winner] < self.min_votes or share < self.min_share:
            return None
        return VotedPlate(winner, count[winner], sum(count.values()), round(share, 3),
                          first, last, round(best[winner], 3))


class TrackVoteManager:
    """Keep independent OCR consensus clusters within each tracked plate box."""

    def __init__(self, gap: float = 2.0, min_votes: int = 2, min_share: float = 0.5,
                 live: bool = False):
        self.gap = gap
        self.min_votes = min_votes
        self.min_share = min_share
        self.live = live
        self._voters = {}
        self._last_seen = {}

    def needs_crop(self, track_id: int, plate: str) -> bool:
        voter = self._voters.get(track_id)
        return voter is not None and not voter.reported and plate in voter.plates

    @staticmethod
    def _same_plate_hypothesis(a: str, b: str, max_edits: int = 2) -> bool:
        """Allow small OCR edits while separating distinct plate identities."""
        if abs(len(a) - len(b)) > max_edits:
            return False
        previous = list(range(len(b) + 1))
        for row, char_a in enumerate(a, start=1):
            current = [row]
            for col, char_b in enumerate(b, start=1):
                current.append(min(
                    current[-1] + 1,
                    previous[col] + 1,
                    previous[col - 1] + (char_a != char_b),
                ))
            if min(current) > max_edits:
                return False
            previous = current
        return previous[-1] <= max_edits

    def add(self, track_id: int, plate: str, conf: float, ts: float):
        """Add a read to its physical-track session and return completed sessions."""
        finished = self.tick(ts)
        voter = self._voters.get(track_id)
        if voter is not None and not any(
            self._same_plate_hypothesis(plate, previous, max_edits=3)
            for previous in voter.plates
        ):
            result = voter.flush()
            if result is not None:
                finished.append(replace(result, track_id=track_id))
            voter = None
        if voter is None:
            voter = self._voters[track_id] = PlateVoter(
                gap=self.gap, min_votes=self.min_votes, min_share=self.min_share,
                fuzzy_variants=True, live=self.live,
            )
        result = voter.add(plate, conf, ts)
        if result is not None:
            finished.append(replace(result, track_id=track_id))
        self._last_seen[track_id] = ts
        return finished

    def tick(self, ts: float):
        """Finalize each plate session after its own read gap expires."""
        finished = []
        for track_id, last_seen in list(self._last_seen.items()):
            if ts - last_seen > self.gap:
                result = self._voters.pop(track_id).flush()
                self._last_seen.pop(track_id)
                if result is not None:
                    finished.append(replace(result, track_id=track_id))
        return finished

    def flush(self):
        """Finalize all remaining plate sessions at end of input."""
        finished = []
        for track_id, voter in self._voters.items():
            result = voter.flush()
            if result is not None:
                finished.append(replace(result, track_id=track_id))
        self._voters.clear()
        self._last_seen.clear()
        return finished


class PlateBoxTracker:
    """Associate plate boxes using IoU with a proximity fallback for fast motion."""

    def __init__(self, max_age: float = 1.0, min_iou: float = 0.4):
        self.max_age = max_age
        self.min_iou = min_iou
        self._tracks = {}
        self._next_id = 1

    @staticmethod
    def _iou(a, b):
        left = max(a[0], b[0])
        top = max(a[1], b[1])
        right = min(a[2], b[2])
        bottom = min(a[3], b[3])
        intersection = max(0, right - left) * max(0, bottom - top)
        area_a = max(0, a[2] - a[0]) * max(0, a[3] - a[1])
        area_b = max(0, b[2] - b[0]) * max(0, b[3] - b[1])
        union = area_a + area_b - intersection
        return intersection / union if union else 0.0

    def assign(self, boxes, timestamp: float):
        """Return one stable ID per xyxy box; unmatched boxes start new tracks."""
        self._tracks = {
            track_id: track for track_id, track in self._tracks.items()
            if timestamp - track[1] <= self.max_age
        }
        pairs = []
        for track_id, track in self._tracks.items():
            previous = track[0]
            prev_w, prev_h = previous[2] - previous[0], previous[3] - previous[1]
            prev_cx, prev_cy = (previous[0] + previous[2]) / 2, (previous[1] + previous[3]) / 2
            for index, box in enumerate(boxes):
                iou = self._iou(box, previous)
                if iou >= self.min_iou:
                    pairs.append((1, iou, track_id, index))
                    continue

                width, height = box[2] - box[0], box[3] - box[1]
                if min(width, prev_w) <= 0 or min(height, prev_h) <= 0:
                    continue
                size_ratio = max(width / prev_w, prev_w / width,
                                 height / prev_h, prev_h / height)
                if size_ratio > 2.0:
                    continue

                center_x = (box[0] + box[2]) / 2
                center_y = (box[1] + box[3]) / 2
                distance = ((center_x - prev_cx) ** 2 + (center_y - prev_cy) ** 2) ** 0.5
                diagonal = max((prev_w ** 2 + prev_h ** 2) ** 0.5,
                               (width ** 2 + height ** 2) ** 0.5)
                normalized_distance = distance / diagonal
                if normalized_distance <= 1.5:
                    # IoU matches rank first; fallback pairs rank by proximity.
                    pairs.append((0, -normalized_distance, track_id, index))

        pairs.sort(reverse=True)
        ids = [None] * len(boxes)
        used_tracks = set()
        for _, _, track_id, index in pairs:
            if track_id in used_tracks or ids[index] is not None:
                continue
            ids[index] = track_id
            used_tracks.add(track_id)

        for index, box in enumerate(boxes):
            if ids[index] is None:
                ids[index] = self._next_id
                self._next_id += 1
            self._tracks[ids[index]] = (tuple(box), timestamp)
        return ids
