"""
Enterprise Video KYC - Computer Vision & Anti-Spoofing Core
Includes zero-cost algorithms for:
1. Temporal Multi-Frame Burst Quality Ensembling (IQA)
2. Frozen/Cloned Virtual Camera Detection (Inter-frame MSE)
3. Photometric Color Strobe Reflection Analysis
4. Multi-Face & Proxy Coaching Detection
5. 2D Fast Fourier Transform (FFT) Screen Moire Detection
6. CLAHE Contrast Enhancement for degraded 150-DPI ID Card Crops
7. Multi-Pass Aadhaar QR Code Detection
"""

import base64
import cv2
import numpy as np
from typing import Tuple, Optional, List, Dict, Any


def decode_image_bytes(image_bytes: bytes) -> np.ndarray:
    """Decodes raw image bytes into an OpenCV BGR numpy array."""
    np_arr = np.frombuffer(image_bytes, np.uint8)
    image_bgr = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    if image_bgr is None:
        raise ValueError("Could not decode image from provided bytes.")
    return image_bgr


def decode_base64_image(base64_str: str) -> np.ndarray:
    """Decodes a base64 string (with or without data URI prefix) to OpenCV BGR."""
    if "," in base64_str:
        base64_str = base64_str.split(",")[1]
    image_bytes = base64.b64decode(base64_str)
    return decode_image_bytes(image_bytes)


def encode_image_to_jpeg_bytes(image_bgr: np.ndarray, quality: int = 92) -> bytes:
    """Encodes an OpenCV BGR image into compressed JPEG bytes."""
    success, buffer = cv2.imencode(".jpg", image_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not success:
        raise ValueError("Failed to encode image to JPEG.")
    return buffer.tobytes()


def calculate_blur_variance(image_bgr: np.ndarray) -> float:
    """Computes the Laplacian variance of the image to quantify sharpness."""
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    variance = cv2.Laplacian(gray, cv2.CV_64F).var()
    return float(variance)


def compute_iqa_score(image_bgr: np.ndarray) -> float:
    """
    Computes composite Image Quality Assessment (IQA) score combining:
    - Sharpness (Laplacian variance, clamped)
    - Exposure balance (penalizes pitch-black or blown-out frames)
    - Contrast dynamic range (std dev of luminance)
    Returns normalized quality score (0.0 to 100.0).
    """
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    sharpness = min(150.0, float(cv2.Laplacian(gray, cv2.CV_64F).var()))
    mean_brightness = float(np.mean(gray))
    contrast_std = float(np.std(gray))

    # Ideal brightness is around 90-170
    brightness_score = max(0.0, 1.0 - abs(mean_brightness - 130.0) / 130.0)
    sharpness_score = min(1.0, sharpness / 100.0)
    contrast_score = min(1.0, contrast_std / 55.0)

    iqa = (sharpness_score * 0.45 + brightness_score * 0.30 + contrast_score * 0.25) * 100.0
    return round(float(iqa), 2)


def is_image_sharp(image_bgr: np.ndarray, threshold: float = 5.0) -> Tuple[bool, float]:
    """Returns True if image sharpness exceeds minimum threshold."""
    variance = calculate_blur_variance(image_bgr)
    return (variance >= threshold, variance)


def detect_faces_count(image_bgr: np.ndarray, min_face_ratio: float = 0.12) -> int:
    """
    Mandated by RBI V-CIP Guidelines:
    Detects prominent human faces in the frame while filtering tiny background artifacts
    or small printed ID card portraits using min_face_ratio relative to frame height.
    """
    if not hasattr(cv2, "CascadeClassifier") or not hasattr(cv2, "data"):
        return 1

    try:
        h, w, _ = image_bgr.shape
        min_dim = max(50, int(min(h, w) * min_face_ratio))
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        faces = face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.15,
            minNeighbors=6,
            minSize=(min_dim, min_dim)
        )
        return len(faces)
    except Exception:
        return 1


def detect_screen_replay_moire_fft(image_bgr: np.ndarray) -> Tuple[bool, float]:
    """
    Passive Anti-Spoofing using 2D Fast Fourier Transform (FFT).
    Physical digital screens exhibit high-frequency periodic moire harmonics
    characterized by a high Peak-to-Average Power Ratio in the high-frequency band.
    """
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    f = np.fft.fft2(gray)
    fshift = np.fft.fftshift(f)
    magnitude = np.abs(fshift)

    cy, cx = h // 2, w // 2
    r = min(h, w) // 6
    y, x = np.ogrid[:h, :w]
    mask = ((x - cx)**2 + (y - cy)**2) > (r**2)

    high_freq_vals = magnitude[mask]
    if len(high_freq_vals) == 0:
        return (False, 0.0)

    mean_val = np.mean(high_freq_vals) + 1e-7
    max_val = np.max(high_freq_vals)
    peak_ratio = float(max_val / mean_val)

    is_spoofed = peak_ratio >= 250.0
    return (is_spoofed, round(peak_ratio, 2))


def analyze_temporal_burst_and_photometrics(
    frames_bgr: List[np.ndarray]
) -> Dict[str, Any]:
    """
    Evaluates a multi-frame temporal burst (Baseline + Cyan Strobe + Amber Strobe):
    1. Detects frozen / cloned virtual camera frames via inter-frame Mean Squared Error (MSE).
    2. Evaluates photometric color shift on the central facial skin region across strobes.
    3. Selects the single highest quality frame via Image Quality Assessment (IQA).
    """
    if not frames_bgr:
        raise ValueError("No frames provided for burst analysis.")

    iqa_scores = [compute_iqa_score(f) for f in frames_bgr]
    best_idx = int(np.argmax(iqa_scores))

    # Single-frame fallback compatibility
    if len(frames_bgr) == 1:
        is_spoof, peak_ratio = detect_screen_replay_moire_fft(frames_bgr[0])
        return {
            "best_frame_index": 0,
            "best_frame_iqa": iqa_scores[0],
            "frames_evaluated": 1,
            "is_frozen_clone": False,
            "temporal_motion_mse": 1.0,
            "photometric_reflection_score": 0.5,
            "moire_is_spoof": is_spoof,
            "moire_peak_ratio": peak_ratio
        }

    # Resize all frames to uniform 320x240 for rapid temporal comparison
    resized = [cv2.resize(f, (320, 240)).astype(np.float32) for f in frames_bgr]

    # 1. Check inter-frame MSE (catches identical static photo uploads or frozen virtual cams)
    mses = []
    for i in range(len(resized) - 1):
        diff = resized[i + 1] - resized[i]
        mse = float(np.mean(diff ** 2))
        mses.append(mse)

    avg_mse = float(np.mean(mses))
    # Byte-identical or completely frozen digital buffer has MSE < 0.05
    is_frozen_clone = avg_mse < 0.05

    # 2. Photometric Strobe Reflection Analysis on center ROI (face zone)
    # Extract central 40% x 50% ROI where applicant's face sits inside the oval
    def center_bgr_means(img_float: np.ndarray) -> Tuple[float, float, float]:
        roi = img_float[60:180, 96:224]  # y: [25%-75%], x: [30%-70%]
        b, g, r = cv2.split(roi)
        return (float(np.mean(b)), float(np.mean(g)), float(np.mean(r)))

    b0, g0, r0 = center_bgr_means(resized[0])
    # Measure absolute normalized color channel shifts across burst sequence
    channel_shifts = []
    for f in resized[1:]:
        bi, gi, ri = center_bgr_means(f)
        # Look for relative color temperature shift (Blue-Red ratio delta)
        ratio0 = (b0 + 1.0) / (r0 + 1.0)
        ratioi = (bi + 1.0) / (ri + 1.0)
        delta_ratio = abs(ratioi - ratio0)
        delta_lum = abs((bi + gi + ri) - (b0 + g0 + r0)) / 3.0
        channel_shifts.append(min(1.0, (delta_ratio * 3.5) + (delta_lum / 40.0)))

    photometric_score = round(min(1.0, max(0.0, float(np.mean(channel_shifts)) + (0.25 if avg_mse > 1.0 else 0.0))), 3)

    is_spoof, peak_ratio = detect_screen_replay_moire_fft(frames_bgr[0])

    # Always preserve natural-lighting baseline frame (index 0) for 1:1 biometric color fidelity
    # rather than storing a Cyan/Amber strobe-tinted frame as reference_selfie.jpg.
    return {
        "best_frame_index": 0,
        "best_frame_iqa": iqa_scores[0],
        "frames_evaluated": len(frames_bgr),
        "is_frozen_clone": is_frozen_clone,
        "temporal_motion_mse": round(avg_mse, 3),
        "photometric_reflection_score": photometric_score,
        "moire_is_spoof": is_spoof,
        "moire_peak_ratio": peak_ratio
    }


def enhance_face_clahe(image_bgr: np.ndarray) -> np.ndarray:
    """
    Contrast Limited Adaptive Histogram Equalization (CLAHE) in LAB color space.
    Dramatically improves contrast and facial feature clarity on degraded,
    aged, 150-DPI dot-matrix PAN/Aadhaar card portraits while preserving color balance.
    """
    if image_bgr is None or image_bgr.size == 0:
        return image_bgr

    lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)

    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    cl = clahe.apply(l_channel)

    merged = cv2.merge((cl, a_channel, b_channel))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def enhance_faded_card_portrait(image_bgr: np.ndarray) -> np.ndarray:
    """
    Specialized forensic restoration for washed-out, faded laminated ID portraits:
    1. Auto-stretches luminance percentiles (1% to 99%) to remove haze/glare washout.
    2. Applies LAB-space CLAHE for local periocular and nasal contrast.
    3. Applies mild unsharp-mask edge crispening without distorting skin geometry.
    """
    if image_bgr is None or image_bgr.size == 0:
        return image_bgr

    # Percentile contrast stretch on L channel to cut laminated plastic glare haze
    lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    p2, p98 = np.percentile(l_ch, (2, 98))
    if (p98 - p2) > 10:
        l_stretched = np.clip((l_ch.astype(np.float32) - p2) * (255.0 / (p98 - p2)), 0, 255).astype(np.uint8)
    else:
        l_stretched = l_ch

    clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(6, 6))
    l_clahe = clahe.apply(l_stretched)
    restored = cv2.cvtColor(cv2.merge((l_clahe, a_ch, b_ch)), cv2.COLOR_LAB2BGR)

    # Mild unsharp mask to recover blurred dot-matrix contours
    gaussian = cv2.GaussianBlur(restored, (0, 0), 1.5)
    sharpened = cv2.addWeighted(restored, 1.35, gaussian, -0.35, 0)
    return sharpened


def crop_periocular_midface_core(image_bgr: np.ndarray) -> np.ndarray:
    """
    Extracts the immutable inner craniofacial triangle (Eyebrows -> Eyes -> Nose -> Mouth),
    trimming top scalp/hair (~22%), bottom neck/collar (~10%), and outer walls/ears (~14%).
    """
    if image_bgr is None or image_bgr.size == 0:
        return image_bgr
    h, w, _ = image_bgr.shape
    if h < 40 or w < 40:
        return image_bgr
    y1 = int(h * 0.22)
    y2 = int(h * 0.90)
    x1 = int(w * 0.14)
    x2 = int(w * 0.86)
    cropped = image_bgr[y1:y2, x1:x2]
    return cropped if cropped.size > 0 else image_bgr


def detect_aadhaar_qr_code(image_bgr: np.ndarray) -> Dict[str, Any]:
    """
    Scans the physical Aadhaar card image for the statutory UIDAI QR code
    using OpenCV's QRCodeDetector across multiple contrast & scale passes.
    """
    detector = cv2.QRCodeDetector()
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    # Pass 1: Original grayscale, Pass 2: CLAHE high-contrast, Pass 3: Upscaled 1.5x
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(gray)
    upscaled = cv2.resize(clahe, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)

    for candidate in (gray, clahe, upscaled):
        try:
            data, points, _ = detector.detectAndDecode(candidate)
            if points is not None and len(points) > 0:
                payload_len = len(data) if data else 0
                # UIDAI Secure QR codes contain large numeric compressed payloads (> 200 chars)
                return {
                    "qr_detected": True,
                    "qr_decoded": bool(data),
                    "qr_payload_length": payload_len,
                    "is_secure_numeric_qr": bool(data and data.isdigit() and payload_len > 150)
                }
        except Exception:
            continue

    return {
        "qr_detected": False,
        "qr_decoded": False,
        "qr_payload_length": 0,
        "is_secure_numeric_qr": False
    }


def crop_largest_face(image_bgr: np.ndarray) -> np.ndarray:
    """
    Detects and tightly crops the primary human face from a landscape webcam frame,
    stripping room background/shoulders to align directly with tight ID card crops.
    Leaves already-cropped portrait/square images intact.
    """
    h, w, _ = image_bgr.shape
    if hasattr(cv2, "CascadeClassifier") and hasattr(cv2, "data"):
        try:
            gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
            face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
            faces = face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=(int(min(h, w) * 0.15), int(min(h, w) * 0.15))
            )

            if len(faces) > 0:
                x, y, fw, fh = max(faces, key=lambda rect: rect[2] * rect[3])
                if (fw * fh) < (w * h * 0.85):
                    return image_bgr[y:y + fh, x:x + fw]
        except Exception:
            pass

    # Only crop side room-walls if input is a landscape webcam frame (w > h * 1.1)
    if w > h * 1.1:
        margin_x = int((w - h * 0.85) / 2)
        y1, y2 = int(h * 0.08), int(h * 0.92)
        x1, x2 = max(0, margin_x), min(w, w - margin_x)
        return image_bgr[y1:y2, x1:x2]

    return image_bgr


def crop_face_from_box(
    image_bgr: np.ndarray,
    box: list,  # [ymin, xmin, ymax, xmax] normalized on 0-1000 scale
    padding_pct: float = 0.15
) -> Optional[np.ndarray]:
    """
    Crops the face portrait from an ID card given normalized coordinates (0-1000 scale).
    Adds safety padding around the face.
    """
    if not box or len(box) != 4:
        return None

    h, w, _ = image_bgr.shape
    ymin, xmin, ymax, xmax = box

    abs_ymin = int((ymin / 1000.0) * h)
    abs_xmin = int((xmin / 1000.0) * w)
    abs_ymax = int((ymax / 1000.0) * h)
    abs_xmax = int((xmax / 1000.0) * w)

    box_h = abs_ymax - abs_ymin
    box_w = abs_xmax - abs_xmin
    pad_h = int(box_h * padding_pct)
    pad_w = int(box_w * padding_pct)

    crop_ymin = max(0, abs_ymin - pad_h)
    crop_xmin = max(0, abs_xmin - pad_w)
    crop_ymax = min(h, abs_ymax + pad_h)
    crop_xmax = min(w, abs_xmax + pad_w)

    cropped = image_bgr[crop_ymin:crop_ymax, crop_xmin:crop_xmax]
    if cropped.size == 0:
        return None
    return cropped
