"""Face recognition using InsightFace / ArcFace models.

Uses 1080p JPEG snapshots (from camera snap endpoints) for best accuracy.
"""

import cv2
import numpy as np
import pickle
import sqlite3
import threading
import logging
import time
from pathlib import Path
from typing import Optional
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class FaceDatabase:
    """SQLite database for face embeddings.

    Thread-safe: uses `check_same_thread=False` with a reentrant lock to
    serialize DB access from the daemon's main thread and IPC handler threads.
    """

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self._conn: Optional[sqlite3.Connection] = None
        # RLock so the same thread can re-acquire (e.g., log_detection -> add_face)
        self._lock = threading.RLock()
        self._init_db()

    def _init_db(self) -> None:
        """Initialize the database schema."""
        # check_same_thread=False is required because IPC handler threads
        # need to access the connection created on the orchestrator's main thread.
        # All access is serialized through self._lock.
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            timeout=10.0,  # 10s lock timeout
        )
        # WAL mode allows concurrent readers + a single writer
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS faces (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                person_name TEXT NOT NULL,
                embedding BLOB NOT NULL,
                source_camera TEXT,
                created_at TEXT NOT NULL,
                last_seen TEXT,
                sample_count INTEGER DEFAULT 1,
                UNIQUE(person_name)
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS detections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                person_name TEXT,
                camera TEXT,
                confidence REAL,
                detected_at TEXT NOT NULL
            )
        """)
        # Index for fast history queries
        self._conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_detections_at
            ON detections(detected_at DESC)
        """)
        self._conn.commit()

    def add_face(self, name: str, embedding: np.ndarray, camera: str = "") -> None:
        """Add or update a person's embedding (averages with existing)."""
        embedding_bytes = pickle.dumps(embedding.astype(np.float32))
        now = datetime.now(timezone.utc).isoformat()

        with self._lock:
            existing = self._conn.execute(
                "SELECT id, embedding, sample_count FROM faces WHERE person_name = ?",
                (name,),
            ).fetchone()

            if existing:
                # Update: running weighted average
                old_embedding = pickle.loads(existing[1])
                sample_count = existing[2] + 1
                # Weighted average (new sample weighted 0.3)
                alpha = 0.3
                new_embedding = (1 - alpha) * old_embedding + alpha * embedding

                self._conn.execute(
                    "UPDATE faces SET embedding = ?, sample_count = ?, last_seen = ? WHERE id = ?",
                    (pickle.dumps(new_embedding.astype(np.float32)), sample_count, now, existing[0]),
                )
                logger.info(f"Updated face embedding for '{name}' (samples: {sample_count})")
            else:
                self._conn.execute(
                    "INSERT INTO faces (person_name, embedding, source_camera, created_at, last_seen) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (name, embedding_bytes, camera, now, now),
                )
                logger.info(f"Added new face: '{name}'")

            self._conn.commit()

    def get_all_faces(self) -> list[dict]:
        """Return all enrolled faces (without embeddings to keep the IPC payload small)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT person_name, source_camera, sample_count, last_seen, created_at "
                "FROM faces ORDER BY person_name"
            ).fetchall()

        return [
            {
                "name": row[0],
                "camera": row[1],
                "samples": row[2],
                "last_seen": row[3],
                "created_at": row[4],
            }
            for row in rows
        ]

    def get_all_faces_with_embeddings(self) -> list[dict]:
        """Return all enrolled faces with their embeddings (for recognition)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT person_name, embedding, source_camera, sample_count, last_seen "
                "FROM faces"
            ).fetchall()

        return [
            {
                "name": row[0],
                "embedding": pickle.loads(row[1]),
                "camera": row[2],
                "samples": row[3],
                "last_seen": row[4],
            }
            for row in rows
        ]

    def delete_face(self, name: str) -> bool:
        """Delete a person from the database."""
        with self._lock:
            try:
                cur = self._conn.execute(
                    "DELETE FROM faces WHERE person_name = ?",
                    (name,)
                )
                self._conn.commit()
                deleted = cur.rowcount > 0
                if deleted:
                    logger.info(f"Deleted face: '{name}'")
                return deleted
            except Exception as e:
                logger.error(f"Failed to delete face '{name}': {e}")
                return False

    def log_detection(self, name: str, camera: str, confidence: float) -> None:
        """Log a recognition event."""
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute(
                "INSERT INTO detections (person_name, camera, confidence, detected_at) "
                "VALUES (?, ?, ?, ?)",
                (name, camera, confidence, now),
            )
            # Update last_seen
            self._conn.execute(
                "UPDATE faces SET last_seen = ? WHERE person_name = ?",
                (now, name),
            )
            self._conn.commit()

    def get_history(self, limit: int = 50) -> list[dict]:
        """Return the most recent N detection events."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT person_name, camera, confidence, detected_at "
                "FROM detections ORDER BY detected_at DESC LIMIT ?",
                (limit,),
            ).fetchall()

        return [
            {
                "name": row[0],
                "camera": row[1],
                "confidence": row[2],
                "detected_at": row[3],
            }
            for row in rows
        ]

    def get_today_count(self) -> int:
        """Return the number of detections today."""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM detections WHERE detected_at LIKE ?",
                (f"{today}%",),
            ).fetchone()
        return row[0] if row else 0

    def close(self) -> None:
        with self._lock:
            if self._conn:
                self._conn.close()
                self._conn = None


class FaceRecognizer:
    """Face recognition using InsightFace models."""

    def __init__(
        self,
        detection_model: Path,
        recognition_model: Path,
        db: FaceDatabase,
        detection_confidence: float = 0.7,
        recognition_threshold: float = 0.6,
    ):
        self.detection_model_path = Path(detection_model)
        self.recognition_model_path = Path(recognition_model)
        self.db = db
        self.detection_confidence = detection_confidence
        self.recognition_threshold = recognition_threshold

        self._face_detector = None
        self._face_recognizer = None
        self._load_models()

    def _load_models(self) -> None:
        """Loads InsightFace-mallit."""
        from insightface.model_zoo import get_model

        if not self.detection_model_path.exists():
            raise FileNotFoundError(f"Detection model not found: {self.detection_model_path}")
        if not self.recognition_model_path.exists():
            raise FileNotFoundError(f"Recognition model not found: {self.recognition_model_path}")

        self._face_detector = get_model(str(self.detection_model_path))
        self._face_detector.prepare(ctx_id=-1, det_thresh=self.detection_confidence)  # -1 = CPU, 0 = GPU (Metal)

        self._face_recognizer = get_model(str(self.recognition_model_path))
        self._face_recognizer.prepare(ctx_id=-1)

        logger.info("Face recognition models loaded")

    def recognize_in_frame(self, frame: np.ndarray, camera_name: str = "") -> list[dict]:
        """Tunnista kasvot yhdestä kuvasta.

        Args:
            frame: BGR-kuva (snap JPEG, 1080p)
            camera_name: Kameran nimi lokitusta varten

        Returns:
            Lista dict:eja: [{name, confidence, bbox}, ...]
        """
        if self._face_detector is None or self._face_recognizer is None:
            return []

        t_start = time.perf_counter()

        # Detect faces
        bboxes, kpss = self._face_detector.detect(frame)

        if bboxes is None or len(bboxes) == 0:
            return []

        results = []
        known_faces = self.db.get_all_faces_with_embeddings()

        for bbox in bboxes:
            x1, y1, x2, y2, score = bbox
            x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)

            # Extract face embedding
            face_crop = frame[y1:y2, x1:x2]
            if face_crop.size == 0:
                continue

            embedding = self._face_recognizer.get_embedding(face_crop)

            if embedding is None:
                continue

            # Compare with known faces
            name, confidence = self._match_embedding(embedding, known_faces)

            results.append(
                {
                    "name": name,
                    "confidence": confidence,
                    "bbox": (x1, y1, x2, y2),
                }
            )

            if name != "unknown":
                self.db.log_detection(name, camera_name, confidence)

        elapsed_ms = (time.perf_counter() - t_start) * 1000
        names = [r["name"] for r in results]
        logger.debug(f"Face recognition: {names} in {elapsed_ms:.1f}ms")

        return results

    def _match_embedding(
        self, embedding: np.ndarray, known_faces: list[dict]
    ) -> tuple[str, float]:
        """Vertaa upotusta tunnettuihin kasvoihin cosine similarityllä.

        Returns:
            (name, confidence) — "unknown" jos ei osumaa.
        """
        if not known_faces:
            return "unknown", 0.0

        best_name = "unknown"
        best_sim = 0.0

        embedding_norm = embedding / (np.linalg.norm(embedding) + 1e-8)

        for face in known_faces:
            known_norm = face["embedding"] / (np.linalg.norm(face["embedding"]) + 1e-8)
            sim = float(np.dot(embedding_norm, known_norm))

            if sim > best_sim:
                best_sim = sim
                best_name = face["name"]

        if best_sim < self.recognition_threshold:
            return "unknown", best_sim

        return best_name, best_sim

    def enroll_person(self, image_paths: list[Path], name: str, camera: str = "") -> int:
        """Enroll a person from multiple images.

        Args:
            image_paths: Paths to images of the person (5-10 images)
            name: Person's name
            camera: Camera name (informational)

        Returns:
            Number of images successfully used.
        """
        embeddings = []
        for path in image_paths:
            emb = self._extract_embedding_from_path(path)
            if emb is not None:
                embeddings.append(emb)

        if not embeddings:
            logger.error(f"No valid embeddings extracted for '{name}'")
            return 0

        # Average embedding
        avg_embedding = np.mean(embeddings, axis=0)
        self.db.add_face(name, avg_embedding, camera)
        logger.info(f"Enrolled '{name}' with {len(embeddings)} images")
        return len(embeddings)

    def enroll_from_image_bytes(self, image_bytes: bytes, name: str, camera: str = "") -> dict:
        """Enroll (or update) a person from a single JPEG/PNG image.

        This is the main entry point used by the Settings UI to add
        sample images one at a time.

        Args:
            image_bytes: Raw image bytes (JPEG/PNG)
            name: Person's name
            camera: Camera name (informational)

        Returns:
            Dict with status and metadata:
              {ok: bool, message: str, samples: int, confidence?: float}
        """
        if not name or not name.strip():
            return {"ok": False, "message": "Name is required"}

        # Decode image from bytes
        nparr = np.frombuffer(image_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            return {"ok": False, "message": "Could not decode image (unsupported format?)"}

        # Detect face
        bboxes, _ = self._face_detector.detect(frame)
        if bboxes is None or len(bboxes) == 0:
            return {
                "ok": False,
                "message": "No face detected in image. Use a clear, well-lit photo.",
            }

        # Use the largest face
        best_bbox = max(bboxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        x1, y1, x2, y2 = (
            int(best_bbox[0]),
            int(best_bbox[1]),
            int(best_bbox[2]),
            int(best_bbox[3]),
        )
        face_crop = frame[y1:y2, x1:x2]
        if face_crop.size == 0:
            return {"ok": False, "message": "Detected face has zero area"}

        # Get the detection confidence from the bbox score
        detection_score = float(best_bbox[4]) if len(best_bbox) > 4 else 1.0

        embedding = self._face_recognizer.get_embedding(face_crop)
        if embedding is None:
            return {"ok": False, "message": "Could not extract face embedding"}

        # Add to database
        self.db.add_face(name, embedding, camera)

        # Get updated sample count
        all_faces = self.db.get_all_faces()
        sample_count = 0
        for f in all_faces:
            if f["name"] == name:
                sample_count = f["samples"]
                break

        return {
            "ok": True,
            "message": f"Added sample for '{name}'",
            "samples": sample_count,
            "detection_confidence": round(detection_score, 3),
        }

    def _extract_embedding_from_path(self, path: Path) -> Optional[np.ndarray]:
        """Extract a face embedding from an image file path."""
        frame = cv2.imread(str(path))
        if frame is None:
            logger.warning(f"Cannot read image: {path}")
            return None

        bboxes, _ = self._face_detector.detect(frame)
        if bboxes is None or len(bboxes) == 0:
            logger.warning(f"No face found in: {path}")
            return None

        # Use the largest face (default: nearest)
        best_bbox = max(bboxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        x1, y1, x2, y2 = int(best_bbox[0]), int(best_bbox[1]), int(best_bbox[2]), int(best_bbox[3])
        face_crop = frame[y1:y2, x1:x2]
        if face_crop.size == 0:
            return None
        return self._face_recognizer.get_embedding(face_crop)
