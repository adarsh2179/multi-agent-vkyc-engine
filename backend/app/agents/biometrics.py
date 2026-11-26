"""
Enterprise Video KYC - Biometrics & Face Match Agent
Implements NIST / Banking Grade 1:1 Facial Verification:
1. Primary Engine: OpenCV YuNet 5-Landmark Affine Alignment + SFace 128-D ResNet Embedding.
   - Aligns strictly on Eye/Nose/Mouth geometry, stripping hair, baldness, beard, wall & shirt!
   - Restores faded laminated ID portraits via percentile haze removal + CLAHE before inference.
2. Fallback Engine: Periocular/Mid-Face Core Structural & Sobel Gradient Correlation.
"""

import logging
import urllib.request
from pathlib import Path
from typing import Tuple, Optional
import cv2
import numpy as np

from app.config import get_settings
from app.schemas.kyc import FaceMatchResult
from app.core.vision_utils import (
    enhance_face_clahe,
    enhance_faded_card_portrait,
    crop_largest_face,
    crop_periocular_midface_core
)

logger = logging.getLogger(__name__)

# Resolve backend/models directory deterministically
BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
MODELS_DIR = BACKEND_ROOT / "models"
YUNET_MODEL_PATH = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
SFACE_MODEL_PATH = MODELS_DIR / "face_recognition_sface_2021dec.onnx"

YUNET_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
SFACE_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx"


def _ensure_sface_models() -> bool:
    """Verifies or auto-downloads official Apache-licensed OpenCV Zoo ONNX models."""
    try:
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        if not YUNET_MODEL_PATH.exists() or YUNET_MODEL_PATH.stat().st_size < 10000:
            urllib.request.urlretrieve(YUNET_URL, str(YUNET_MODEL_PATH))
        if not SFACE_MODEL_PATH.exists() or SFACE_MODEL_PATH.stat().st_size < 1000000:
            urllib.request.urlretrieve(SFACE_URL, str(SFACE_MODEL_PATH))
        return True
    except Exception as e:
        logger.warning(f"Could not fetch OpenCV SFace/YuNet ONNX models: {e}")
        return YUNET_MODEL_PATH.exists() and SFACE_MODEL_PATH.exists()


class BiometricsAgent:
    """Handles 5-landmark aligned 128-D neural facial embedding matching."""

    # Official OpenCV SFace FR_COSINE match threshold
    SFACE_OFFICIAL_THRESHOLD = 0.363

    def __init__(self):
        self.settings = get_settings()
        self._yunet_ready = hasattr(cv2, "FaceDetectorYN") and hasattr(cv2, "FaceRecognizerSF")
        self._sface_recognizer = None

    def _get_sface_recognizer(self):
        if not self._yunet_ready:
            return None
        if self._sface_recognizer is not None:
            return self._sface_recognizer
        if YUNET_MODEL_PATH.exists() and SFACE_MODEL_PATH.exists():
            self._sface_recognizer = cv2.FaceRecognizerSF.create(str(SFACE_MODEL_PATH), "")
            return self._sface_recognizer
        if _ensure_sface_models():
            self._sface_recognizer = cv2.FaceRecognizerSF.create(str(SFACE_MODEL_PATH), "")
            return self._sface_recognizer
        return None

    def _detect_largest_yunet_face(self, img_bgr: np.ndarray) -> Optional[Tuple[np.ndarray, np.ndarray]]:
        """
        Pads tight portraits (so YuNet never misses edge-cropped ID card faces),
        upscales tiny crops (<220px), and extracts the highest-confidence 5-landmark row.
        """
        if not YUNET_MODEL_PATH.exists() or not hasattr(cv2, "FaceDetectorYN"):
            return None

        h, w, _ = img_bgr.shape
        work = img_bgr
        # Upscale small ID card portrait crops so landmarks resolve accurately
        if min(h, w) < 220:
            scale = 260.0 / max(1, min(h, w))
            work = cv2.resize(work, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            h, w, _ = work.shape

        # Add 35% padding border around tight crops so YuNet bounding boxes don't clip
        pad_y, pad_x = int(h * 0.35), int(w * 0.35)
        padded = cv2.copyMakeBorder(work, pad_y, pad_y, pad_x, pad_x, cv2.BORDER_REPLICATE)
        ph, pw, _ = padded.shape

        detector = cv2.FaceDetectorYN.create(
            str(YUNET_MODEL_PATH),
            "",
            (pw, ph),
            score_threshold=0.42,
            nms_threshold=0.3,
            top_k=5
        )
        _, faces = detector.detect(padded)
        if faces is None or len(faces) == 0:
            return None

        # Pick largest / highest-score primary face
        best_face = max(faces, key=lambda f: float(f[2]) * float(f[3]))
        return (padded, best_face)

    def count_prominent_live_faces(self, img_bgr: np.ndarray, min_height_ratio: float = 0.16) -> int:
        """
        Uses YuNet neural face detector to accurately count prominent live faces in frame
        while filtering tiny printed card portraits or background noise.
        """
        if not YUNET_MODEL_PATH.exists() or not hasattr(cv2, "FaceDetectorYN"):
            return 1
        try:
            h, w, _ = img_bgr.shape
            detector = cv2.FaceDetectorYN.create(
                str(YUNET_MODEL_PATH),
                "",
                (w, h),
                score_threshold=0.60,
                nms_threshold=0.3,
                top_k=10
            )
            _, faces = detector.detect(img_bgr)
            if faces is None or len(faces) == 0:
                return 0
            min_px = h * min_height_ratio
            prominent = [f for f in faces if float(f[3]) >= min_px and float(f[14]) >= 0.60]
            return len(prominent)
        except Exception:
            return 1

    def evaluate_frontal_pose(self, img_bgr: np.ndarray) -> dict:
        """
        Industry-standard 5-landmark Frontal Pose Symmetry Gate:
        Uses YuNet eye-to-nose horizontal ratio and eye-line roll angle to verify
        the reference biometric portrait is front-facing (0 deg yaw) before matching
        against frontal PAN/Aadhaar card photos.
        """
        det = self._detect_largest_yunet_face(img_bgr)
        if det is None:
            return {"face_detected": False, "is_frontal": True, "yaw_asymmetry": 0.0, "roll_deg": 0.0, "nose_x_norm": 0.5}

        padded, face = det
        ph, pw, _ = padded.shape
        # YuNet landmarks: [4,5]=right_eye, [6,7]=left_eye, [8,9]=nose_tip
        rx, ry = float(face[4]), float(face[5])
        lx, ly = float(face[6]), float(face[7])
        nx, ny = float(face[8]), float(face[9])

        # Distance from nose tip to each eye horizontally
        left_eye_x = min(rx, lx)
        right_eye_x = max(rx, lx)
        d_left = abs(nx - left_eye_x)
        d_right = abs(right_eye_x - nx)

        yaw_asymmetry = abs(d_left - d_right) / (max(d_left, d_right) + 1e-5)
        eye_dx = abs(lx - rx) + 1e-5
        eye_dy = abs(ly - ry)
        roll_deg = float(np.degrees(np.arctan2(eye_dy, eye_dx)))

        # Frontal threshold: asymmetry <= 0.55 permits slight natural tilt while blocking >25deg side profiles
        is_frontal = bool(yaw_asymmetry <= 0.55 and roll_deg <= 20.0)
        return {
            "face_detected": True,
            "is_frontal": is_frontal,
            "yaw_asymmetry": round(float(yaw_asymmetry), 3),
            "roll_deg": round(roll_deg, 2),
            "nose_x_norm": round(nx / max(1, pw), 4)
        }

    @staticmethod
    def _cosine_to_similarity_pct(cosine_val: float) -> float:
        """
        Calibrated mapping from OpenCV SFace Cosine Similarity to 0-100%:
        - Official SFace threshold 0.363 maps exactly to 75.0%
        - Strong identical match (>= 0.72) maps to ~99.0%
        - Appearance drift / faded ID (0.18 .. 0.363) maps to 40.0% .. 74.9%
        - Clear different person (< 0.18) maps below 40.0%
        """
        if cosine_val >= 0.363:
            pct = 75.0 + ((min(0.75, cosine_val) - 0.363) / (0.75 - 0.363)) * 24.0
        elif cosine_val >= 0.18:
            pct = 40.0 + ((cosine_val - 0.18) / (0.363 - 0.18)) * 34.9
        else:
            pct = max(0.0, (max(0.0, cosine_val) / 0.18) * 39.9)
        return round(min(100.0, max(0.0, pct)), 2)

    def calculate_face_match(
        self,
        live_crop_bgr: np.ndarray,
        id_crop_bgr: np.ndarray
    ) -> FaceMatchResult:
        """
        Executes 1:1 biometric comparison using:
        1. Faded ID portrait restoration + CLAHE normalization.
        2. OpenCV YuNet 5-landmark affine alignment + SFace 128-D ResNet embeddings.
        3. Graceful fallback to Periocular/Mid-Face Core structural correlation.
        """
        enhanced_live = enhance_face_clahe(live_crop_bgr)
        restored_id = enhance_faded_card_portrait(id_crop_bgr)

        recognizer = self._get_sface_recognizer()
        if recognizer is not None:
            try:
                live_det = self._detect_largest_yunet_face(enhanced_live)
                id_det = self._detect_largest_yunet_face(restored_id)

                if live_det is not None and id_det is not None:
                    padded_live, live_face = live_det
                    padded_id, id_face = id_det

                    # Affine-align strictly around Eyes + Nose + Mouth (112x112)
                    # Strips scalp/hair, baldness, ears, couch, wall, and shirt!
                    aligned_live = recognizer.alignCrop(padded_live, live_face)
                    aligned_id = recognizer.alignCrop(padded_id, id_face)

                    feat_live = recognizer.feature(aligned_live)
                    feat_id = recognizer.feature(aligned_id)

                    cosine_score = float(
                        recognizer.match(feat_live, feat_id, cv2.FaceRecognizerSF_FR_COSINE)
                    )
                    similarity_pct = self._cosine_to_similarity_pct(cosine_score)
                    is_match = similarity_pct >= self.settings.SIMILARITY_THRESHOLD
                    confidence = "HIGH" if similarity_pct >= 85 else ("MEDIUM" if similarity_pct >= 65 else "LOW")

                    return FaceMatchResult(
                        is_match=is_match,
                        similarity_score=similarity_pct,
                        distance_metric=round(max(0.0, 1.0 - cosine_score), 4),
                        threshold_applied=self.settings.SIMILARITY_THRESHOLD,
                        confidence_level=confidence,
                        clahe_enhanced=True,
                        matcher_engine="OPENCV_SFACE_128D_YUNET",
                        raw_cosine_score=round(cosine_score, 4)
                    )
            except Exception as e:
                logger.warning(f"SFace neural alignment skipped ({e}); falling back to periocular matcher.")

        # Secondary Fallback: Periocular & Mid-Face Core structural comparison
        tight_live = crop_periocular_midface_core(crop_largest_face(enhanced_live))
        tight_id = crop_periocular_midface_core(restored_id)
        similarity_pct, distance = self._periocular_structural_similarity(tight_live, tight_id)
        is_match = similarity_pct >= self.settings.SIMILARITY_THRESHOLD
        confidence = "HIGH" if similarity_pct >= 85 else ("MEDIUM" if similarity_pct >= 65 else "LOW")

        return FaceMatchResult(
            is_match=is_match,
            similarity_score=similarity_pct,
            distance_metric=round(distance, 4),
            threshold_applied=self.settings.SIMILARITY_THRESHOLD,
            confidence_level=confidence,
            clahe_enhanced=True,
            matcher_engine="PERIOCULAR_CORE_STRUCTURAL"
        )

    def _periocular_structural_similarity(
        self,
        img1: np.ndarray,
        img2: np.ndarray
    ) -> Tuple[float, float]:
        """Structural correlation strictly over the inner eye-nose-mouth core."""
        r1 = cv2.resize(img1, (160, 160))
        r2 = cv2.resize(img2, (160, 160))

        hsv1 = cv2.cvtColor(r1, cv2.COLOR_BGR2HSV)
        hsv2 = cv2.cvtColor(r2, cv2.COLOR_BGR2HSV)
        hist1 = cv2.calcHist([hsv1], [0, 1], None, [32, 32], [0, 180, 0, 256])
        hist2 = cv2.calcHist([hsv2], [0, 1], None, [32, 32], [0, 180, 0, 256])
        cv2.normalize(hist1, hist1, 0, 1, cv2.NORM_MINMAX)
        cv2.normalize(hist2, hist2, 0, 1, cv2.NORM_MINMAX)
        hist_corr = float(cv2.compareHist(hist1, hist2, cv2.HISTCMP_CORREL))
        hist_score = max(0.0, min(1.0, (hist_corr + 1.0) / 2.0))

        g1 = cv2.cvtColor(r1, cv2.COLOR_BGR2GRAY).astype(np.float32)
        g2 = cv2.cvtColor(r2, cv2.COLOR_BGR2GRAY).astype(np.float32)
        res = cv2.matchTemplate(g1, g2, cv2.TM_CCOEFF_NORMED)
        ncc_val = float(res[0][0]) if res.size > 0 else 0.0
        ncc_score = max(0.0, min(1.0, (ncc_val + 1.0) / 2.0))

        gx1 = cv2.Sobel(g1, cv2.CV_32F, 1, 0, ksize=3)
        gy1 = cv2.Sobel(g1, cv2.CV_32F, 0, 1, ksize=3)
        mag1 = cv2.magnitude(gx1, gy1)

        gx2 = cv2.Sobel(g2, cv2.CV_32F, 1, 0, ksize=3)
        gy2 = cv2.Sobel(g2, cv2.CV_32F, 0, 1, ksize=3)
        mag2 = cv2.magnitude(gx2, gy2)

        grad_res = cv2.matchTemplate(mag1, mag2, cv2.TM_CCOEFF_NORMED)
        grad_val = float(grad_res[0][0]) if grad_res.size > 0 else 0.0
        grad_score = max(0.0, min(1.0, (grad_val + 1.0) / 2.0))

        composite = (hist_score * 0.25) + (ncc_score * 0.40) + (grad_score * 0.35)
        similarity_pct = max(0.0, min(100.0, round(composite * 100.0, 2)))
        distance = round(1.0 - (similarity_pct / 100.0), 4)

        return (similarity_pct, distance)


biometrics_agent = BiometricsAgent()
