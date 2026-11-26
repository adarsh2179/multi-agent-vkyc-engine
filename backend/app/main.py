"""
Enterprise Video KYC Platform - Production FastAPI Application
Orchestrates Dual-Track Multi-Agent Video KYC Workflows:
- Track A: Banking & Fintech Video KYC (RBI V-CIP Section 18) -> Selfie + PAN + Aadhaar
- Track B: Capital Markets & Wealth e-KYC (SEBI / CKYC / KRA) -> Selfie + PAN + Aadhaar + Specimen Signature
- Two-Strike Zero-Trust Third-Party Proxy Defense (Strike 1 Warning -> Strike 2 Termination & Purge)
- Dual Server-Side Geo-IP & Client GPS Verification
- Inactivity Step Timer & Atomic Rollback Purging (HTTP 408 / /rollback)
- Decoupled Two-Phase Liveness (Active Motion + 0-deg Frontal Reference + Photometric Strobe)
- 5-Landmark YuNet + 128-D SFace Neural Biometrics + Craniofacial Drift Adjudication
- Official SHA-256 Vector PDF Dossier
"""

import logging
from pathlib import Path
from typing import Optional, List
import cv2
import numpy as np
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.config import get_settings
from app.schemas.kyc import (
    KYCStep,
    KYCTrack,
    ConsentPayload,
    DocumentType,
    DocumentExtractionResult,
    SignatureVerificationResult,
    AuditCertificate,
    FaceMatchResult,
    GeolocationData
)
from app.core.vision_utils import (
    decode_image_bytes,
    is_image_sharp,
    crop_face_from_box,
    encode_image_to_jpeg_bytes,
    detect_faces_count,
    analyze_temporal_burst_and_photometrics,
    detect_aadhaar_qr_code,
    enhance_faded_card_portrait
)
from app.core.pdf_generator import generate_kyc_audit_pdf
from app.core.cloud_storage import storage_vault
from app.agents.orchestrator import orchestrator_agent
from app.agents.document_ocr import document_agent
from app.agents.biometrics import biometrics_agent
from app.agents.compliance import compliance_agent, validate_pan_structure

logger = logging.getLogger("uvicorn.error")
settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    description="Regulatory compliant, zero-cost Edge-Cloud Multi-Agent Video KYC Engine",
    version="2.2.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _check_session_active(session_id: str) -> dict:
    """Validates session exists, was not terminated/rolled back, and has not expired."""
    session = storage_vault.get_session_state(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.get("terminated"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=session.get("rollback_reason") or "Session terminated due to security violation."
        )
    if session.get("rolled_back"):
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Session was rolled back due to inactivity. Please restart verification."
        )
    if orchestrator_agent.is_step_expired(session_id):
        orchestrator_agent.rollback_session(
            session_id,
            reason="Step inactivity timeout exceeded (90s limit)."
        )
        raise HTTPException(
            status_code=status.HTTP_408_REQUEST_TIMEOUT,
            detail="Session timed out due to inactivity (90 seconds). All temporary captures were securely rolled back."
        )
    return session


def _handle_proxy_violation(session_id: str, step_name: str):
    """
    Two-Strike Escalation for third-party presence in frame:
    - Strike 1: HTTP 400 warning + frame rejection.
    - Strike 2: HTTP 403 immediate session termination + PII purge.
    """
    strike_res = orchestrator_agent.record_proxy_strike(session_id, step_name)
    logger.warning(f"Session {session_id} proxy strike {strike_res['strike_count']} at {step_name}")
    if strike_res["terminated"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=strike_res["detail"])
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=strike_res["detail"])


@app.get("/health", tags=["System"])
async def health_check():
    """Health & Readiness probe for cloud orchestrators (AWS / Docker)."""
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": "2.2.0",
        "environment": settings.APP_ENV,
        "gemini_configured": bool(settings.GEMINI_API_KEY),
        "storage_mode": "MOCK_LOCAL" if settings.USE_MOCK_AWS else "AWS_S3_DYNAMO",
        "step_timeout_seconds": orchestrator_agent.STEP_TIMEOUT_SECONDS
    }


# ==============================================================================
# Phase 1: Session, Regulatory Track, Consent & Dual IP-GPS Verification
# ==============================================================================

@app.post("/api/v1/session/start", tags=["Session"])
async def start_kyc_session(
    user_full_name: str = Form(...),
    kyc_track: KYCTrack = Form(default=KYCTrack.BANKING_RBI_VCIP)
):
    """Initializes a new KYC session for Banking (RBI) or Capital Markets (SEBI)."""
    session_data = orchestrator_agent.create_session(user_full_name.strip(), kyc_track=kyc_track)
    return session_data


@app.post("/api/v1/session/{session_id}/rollback", tags=["Session"])
async def rollback_kyc_session(session_id: str, reason: str = Form(default="Inactivity timeout or user cancellation")):
    """Atomically rolls back the KYC process and deletes all temporary PII artifacts."""
    session = storage_vault.get_session_state(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    rolled = orchestrator_agent.rollback_session(session_id, reason=reason)
    logger.warning(f"Session {session_id} rolled back: {reason}")
    return {
        "status": "rolled_back",
        "session_id": session_id,
        "reason": rolled["rollback_reason"]
    }


@app.post("/api/v1/session/{session_id}/consent", tags=["Session"])
async def submit_consent(session_id: str, payload: ConsentPayload, request: Request):
    """Records electronic consent and performs Dual IP-GPS Verification."""
    session = _check_session_active(session_id)

    forwarded_for = request.headers.get("X-Forwarded-For")
    client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else (request.client.host if request.client else "127.0.0.1")

    verified_geo = compliance_agent.verify_ip_and_gps_consistency(
        client_ip=client_ip,
        gps_lat=payload.geolocation.latitude,
        gps_lon=payload.geolocation.longitude,
        accuracy_meters=payload.geolocation.accuracy_meters
    )

    if not verified_geo.is_within_jurisdiction:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Sovereign Jurisdiction Violation (RBI V-CIP Section 18): "
                f"Customer must be physically located within India. "
                f"Observed GPS: ({verified_geo.latitude:.2f}, {verified_geo.longitude:.2f}), "
                f"IP Country: {verified_geo.ip_country_code}."
            )
        )

    consent_dict = payload.model_dump(mode="json")
    consent_dict["geolocation"] = verified_geo.model_dump(mode="json")
    session["consent"] = consent_dict
    storage_vault.save_session_state(session_id, session)

    orchestrator_agent.update_step(session_id, KYCStep.CONSENT_GRANTED)
    orchestrator_agent.update_step(session_id, KYCStep.GEO_VERIFIED)

    return {
        "status": "success",
        "step": KYCStep.GEO_VERIFIED.value,
        "geolocation": verified_geo
    }


# ==============================================================================
# Phase 2: Decoupled Two-Phase Liveness, Specs Gate & Two-Strike Proxy Guard
# ==============================================================================

@app.get("/api/v1/session/{session_id}/challenge", tags=["Liveness"])
async def get_liveness_challenge(session_id: str):
    """Issues randomized anti-replay challenge + photometric strobe sequence + step timer."""
    _check_session_active(session_id)
    challenge = orchestrator_agent.issue_liveness_challenge(session_id)
    return challenge


@app.post("/api/v1/session/{session_id}/verify-liveness", tags=["Liveness"])
async def verify_liveness_and_save_selfie(
    session_id: str,
    frames: List[UploadFile] = File(default=[]),
    challenge_frame: Optional[UploadFile] = File(default=None),
    selfie_file: Optional[UploadFile] = File(default=None)
):
    """Evaluates two-phase liveness with 2-strike third-party proxy enforcement."""
    session = _check_session_active(session_id)

    upload_list = list(frames) if frames else ([] if selfie_file is None else [selfie_file])
    if not upload_list:
        raise HTTPException(status_code=400, detail="No live video frame received. Please capture again.")

    raw_bytes_list = []
    frames_bgr = []
    for f in upload_list:
        data = await f.read()
        if len(data) == 0:
            continue
        raw_bytes_list.append(data)
        frames_bgr.append(decode_image_bytes(data))

    if not frames_bgr:
        raise HTTPException(status_code=400, detail="Empty frame payload received.")

    burst_metrics = analyze_temporal_burst_and_photometrics(frames_bgr)

    if burst_metrics["is_frozen_clone"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Static Replay / Virtual Camera Spoof Detected: Burst frames were identical with zero micro-motion."
        )

    best_idx = burst_metrics["best_frame_index"]
    best_frame_bgr = frames_bgr[best_idx]
    best_frame_bytes = raw_bytes_list[best_idx]

    _, variance = is_image_sharp(best_frame_bgr, threshold=2.0)
    if variance < 2.0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Camera frame is completely dark or lens is covered. Please improve room lighting and try again."
        )

    # Check 1 (Two-Strike Proxy Guard via YuNet neural detector)
    if biometrics_agent.count_prominent_live_faces(best_frame_bgr, min_height_ratio=0.16) > 1:
        _handle_proxy_violation(session_id, "Live Biometric Liveness")

    # Check 2 (Frontal Head-Pose Symmetry Gate)
    pose_eval = biometrics_agent.evaluate_frontal_pose(best_frame_bgr)
    burst_metrics["frontal_pose"] = pose_eval
    if pose_eval.get("face_detected") and not pose_eval.get("is_frontal"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Head Not Centered: For accurate matching against your PAN/Aadhaar photo, look STRAIGHT ahead into the camera during Step 2 (Frontal Portrait Capture)."
        )

    # Check 3 (Active Challenge Motion Verification)
    if challenge_frame is not None:
        chal_bytes = await challenge_frame.read()
        if len(chal_bytes) > 0:
            chal_bgr = decode_image_bytes(chal_bytes)
            if biometrics_agent.count_prominent_live_faces(chal_bgr, min_height_ratio=0.16) > 1:
                _handle_proxy_violation(session_id, "Active Liveness Challenge")
            r_base = cv2.resize(best_frame_bgr, (320, 240)).astype("float32")
            r_chal = cv2.resize(chal_bgr, (320, 240)).astype("float32")
            chal_mse = float(np.mean((r_base - r_chal) ** 2))
            burst_metrics["challenge_motion_mse"] = round(chal_mse, 2)
            if chal_mse < 0.05:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Challenge Motion Not Detected: Challenge frame and frontal portrait were identical. Perform the live prompt before capturing."
                )

    # Check 4 (Multimodal Specs / Mask / Cap / Multi-Person Proxy Inspection)
    occlusion = await document_agent.inspect_selfie_occlusion(best_frame_bytes)
    if occlusion.multiple_people_visible:
        _handle_proxy_violation(session_id, "Live Biometric Liveness")
    if occlusion.wearing_eyeglasses_or_sunglasses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Eyeglasses / Specs Detected: Please remove your spectacles or sunglasses and capture again for accurate biometric matching."
        )
    if occlusion.wearing_mask_or_cap:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Facial Obstruction Detected: Please remove any cap, hat, scarf, or face mask and capture again."
        )
    if occlusion.is_screen_or_photo_spoof:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Spoof Attack Detected: Digital screen or flat photograph detected instead of live physical human presence."
        )

    selfie_url = storage_vault.save_image(session_id, "reference_selfie.jpg", best_frame_bytes)
    session["selfie_url"] = selfie_url
    session["liveness_passed"] = True
    session["liveness_telemetry"] = burst_metrics
    storage_vault.save_session_state(session_id, session)

    orchestrator_agent.update_step(session_id, KYCStep.LIVENESS_PASSED)

    return {
        "status": "success",
        "selfie_url": selfie_url,
        "sharpness_score": round(variance, 2),
        "telemetry": burst_metrics,
        "message": "Clear unobstructed frontal face verified and registered."
    }


# ==============================================================================
# Phase 3: Document Inspection, Front/Back Gate, Portrait Crop & Proxy Guard
# ==============================================================================

@app.post("/api/v1/session/{session_id}/upload-document", tags=["Document OCR"])
async def upload_and_inspect_document(
    session_id: str,
    document_type: DocumentType = Form(...),
    document_file: UploadFile = File(...)
):
    """Inspects physical PAN/Aadhaar front side, checks 2-strike proxy intrusion, and extracts portrait."""
    session = _check_session_active(session_id)

    image_bytes = await document_file.read()
    if len(image_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty document frame received.")

    image_bgr = decode_image_bytes(image_bytes)

    variance = is_image_sharp(image_bgr, threshold=2.0)[1]
    if variance < 2.0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document image is too dark or camera is obscured. Please provide good room lighting."
        )

    # Check if >1 large foreground live faces appear in document frame (ignoring small card portrait)
    if biometrics_agent.count_prominent_live_faces(image_bgr, min_height_ratio=0.22) > 1:
        _handle_proxy_violation(session_id, f"{document_type.value.replace('_', ' ')} Capture")

    doc_file_name = f"{document_type.value.lower()}_card.jpg"
    doc_url = storage_vault.save_image(session_id, doc_file_name, image_bytes)

    try:
        analysis_result = await document_agent.analyze_document(image_bytes, expected_type=document_type)
    except ValueError as err:
        logger.error(f"Session {session_id} document inspection error: {err}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not inspect document clearly. Please hold your physical card closer to the camera with even lighting and retake."
        )

    if analysis_result.extra_live_person_in_frame:
        _handle_proxy_violation(session_id, f"{document_type.value.replace('_', ' ')} Capture")

    analysis_result.document_image_s3_url = doc_url

    if not analysis_result.is_valid_id or analysis_result.document_type == DocumentType.UNKNOWN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not detect a valid {document_type.value.replace('_', ' ')}. Please hold the physical card closer inside the green border with clear lighting."
        )

    if analysis_result.document_type != document_type:
        expected_str = document_type.value.replace('_', ' ')
        detected_str = analysis_result.document_type.value.replace('_', ' ')
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Document Type Mismatch: Detected {detected_str}, but a physical {expected_str} is required for this step. Please hold up your {expected_str}."
        )

    if analysis_result.card_side == "BACK":
        card_name = document_type.value.replace('_', ' ')
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Back Side of Card Detected: You showed the back side of your {card_name}. Please flip the card and present the FRONT side containing your photo, name, and ID number."
        )

    if document_type == DocumentType.PAN_CARD and analysis_result.id_number_masked:
        analysis_result.id_checksum_valid = validate_pan_structure(analysis_result.id_number_masked)

    if document_type == DocumentType.AADHAAR_CARD:
        qr_info = detect_aadhaar_qr_code(image_bgr)
        if qr_info["qr_detected"]:
            analysis_result.qr_code_detected = True
        analysis_result.extracted_metadata["qr_forensics"] = qr_info

    face_crop = None
    if analysis_result.face_bounding_box:
        face_crop = crop_face_from_box(image_bgr, analysis_result.face_bounding_box)

    if face_crop is None:
        det = biometrics_agent._detect_largest_yunet_face(image_bgr)
        if det is not None:
            padded_card, row = det
            x, y, fw, fh = [int(v) for v in row[:4]]
            candidate_crop = padded_card[max(0, y):y + fh, max(0, x):x + fw]
            if candidate_crop.size > 0:
                face_crop = candidate_crop

    if face_crop is None or face_crop.size == 0:
        card_name = document_type.value.replace('_', ' ')
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Card Portrait Photo Missing: Could not locate your photograph on the {card_name}. Please flip to the FRONT side and avoid covering the photo with your fingers or flash glare."
        )

    face_bytes = encode_image_to_jpeg_bytes(face_crop)
    face_crop_url = storage_vault.save_image(session_id, f"{document_type.value.lower()}_face_crop.jpg", face_bytes)
    analysis_result.cropped_face_s3_url = face_crop_url

    if document_type == DocumentType.PAN_CARD:
        session["pan_result"] = analysis_result.model_dump(mode="json")
        session["pan_verified"] = True
        orchestrator_agent.update_step(session_id, KYCStep.PAN_VERIFIED)
    elif document_type == DocumentType.AADHAAR_CARD:
        session["aadhaar_result"] = analysis_result.model_dump(mode="json")
        session["aadhaar_verified"] = True
        orchestrator_agent.update_step(session_id, KYCStep.AADHAAR_VERIFIED)

    storage_vault.save_session_state(session_id, session)
    return analysis_result


# ==============================================================================
# Phase 3B: Conditional Specimen Signature Step (Mandatory for SEBI / CKYC)
# ==============================================================================

@app.post("/api/v1/session/{session_id}/upload-signature", tags=["SEBI Signature"])
async def upload_and_verify_signature(
    session_id: str,
    capture_mode: str = Form(default="CANVAS_PAD"),
    signature_file: UploadFile = File(...)
):
    """
    Captures and verifies specimen signature (required for Capital Markets SEBI / CKYC):
    - Enforces Two-Strike Proxy Guard if captured via live paper camera.
    - Rejects blank/empty sheets and compares strokes against PAN Card signature.
    """
    session = _check_session_active(session_id)

    sig_bytes = await signature_file.read()
    if len(sig_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty signature frame received.")

    sig_bgr = decode_image_bytes(sig_bytes)

    if capture_mode == "LIVE_PAPER_CAMERA":
        if biometrics_agent.count_prominent_live_faces(sig_bgr, min_height_ratio=0.18) > 1:
            _handle_proxy_violation(session_id, "Specimen Signature Capture")

    pan_bytes = storage_vault.load_image(session_id, "pan_card_card.jpg")

    sig_res = await document_agent.verify_specimen_signature(
        signature_bytes=sig_bytes,
        pan_card_bytes=pan_bytes,
        capture_mode=capture_mode
    )

    if not sig_res.is_valid_signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Signature Not Legible: Please provide a clear handwritten signature on white paper or draw clearly on the pad."
        )

    sig_url = storage_vault.save_image(session_id, "specimen_signature.jpg", sig_bytes)
    sig_res.signature_url = sig_url

    session["signature_result"] = sig_res.model_dump(mode="json")
    session["signature_verified"] = True
    storage_vault.save_session_state(session_id, session)

    orchestrator_agent.update_step(session_id, KYCStep.SIGNATURE_VERIFIED)
    return sig_res


# ==============================================================================
# Phase 4: Biometric Matching & Compliance Audit Decision
# ==============================================================================

@app.post("/api/v1/session/{session_id}/finalize-audit", tags=["Audit & Decision"])
async def finalize_kyc_audit(session_id: str):
    """Finalizes Video KYC verification across Banking (RBI) or Capital Markets (SEBI)."""
    session = storage_vault.get_session_state(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    user_name = session.get("user_full_name", "UNKNOWN")
    kyc_track = KYCTrack(session.get("kyc_track", KYCTrack.BANKING_RBI_VCIP.value))
    consent_data = session.get("consent", {})
    geo_data = consent_data.get("geolocation", {"latitude": 19.0760, "longitude": 72.8777, "is_within_jurisdiction": True})
    geo_obj = GeolocationData(**geo_data)

    pan_data = session.get("pan_result")
    aadhaar_data = session.get("aadhaar_result")
    sig_data = session.get("signature_result")

    pan_result = DocumentExtractionResult(**pan_data) if pan_data else None
    aadhaar_result = DocumentExtractionResult(**aadhaar_data) if aadhaar_data else None
    sig_result = SignatureVerificationResult(**sig_data) if sig_data else None

    selfie_bytes = storage_vault.load_image(session_id, "reference_selfie.jpg")
    crop_candidates = []
    for crop_name in ("pan_card_face_crop.jpg", "aadhaar_card_face_crop.jpg"):
        c_bytes = storage_vault.load_image(session_id, crop_name)
        if c_bytes:
            crop_candidates.append((crop_name, c_bytes))

    forensic_adjudication = None

    if selfie_bytes and crop_candidates:
        selfie_bgr = decode_image_bytes(selfie_bytes)
        matches = []
        for crop_name, c_bytes in crop_candidates:
            id_crop_bgr = decode_image_bytes(c_bytes)
            m = biometrics_agent.calculate_face_match(selfie_bgr, id_crop_bgr)
            matches.append((m, crop_name, c_bytes))
        face_match, best_crop_name, best_crop_bytes = max(matches, key=lambda item: item[0].similarity_score)
        best_crop_url = f"/api/v1/vault/{session_id}/{best_crop_name}"

        if 35.0 <= face_match.similarity_score < settings.SIMILARITY_THRESHOLD:
            restored_crop_bgr = enhance_faded_card_portrait(decode_image_bytes(best_crop_bytes))
            restored_crop_bytes = encode_image_to_jpeg_bytes(restored_crop_bgr)
            forensic_adjudication = await document_agent.adjudicate_face_comparison(
                selfie_bytes,
                restored_crop_bytes
            )
    else:
        face_match = FaceMatchResult(
            is_match=False,
            similarity_score=0.0,
            distance_metric=1.0,
            threshold_applied=75.0,
            confidence_level="LOW"
        )
        best_crop_url = None

    certificate = compliance_agent.cross_check_and_audit(
        session_id=session_id,
        user_declared_name=user_name,
        geolocation=geo_obj,
        pan_result=pan_result,
        aadhaar_result=aadhaar_result,
        face_match_result=face_match,
        liveness_telemetry=session.get("liveness_telemetry", {}),
        forensic_adjudication=forensic_adjudication,
        kyc_track=kyc_track,
        signature_result=sig_result
    )

    certificate.selfie_url = session.get("selfie_url")
    certificate.id_face_crop_url = best_crop_url or (
        pan_result.cropped_face_s3_url if (pan_result and pan_result.cropped_face_s3_url)
        else (aadhaar_result.cropped_face_s3_url if aadhaar_result else None)
    )

    session["audit_certificate"] = certificate.model_dump(mode="json")
    orchestrator_agent.update_step(session_id, KYCStep.DECISION_GENERATED)
    storage_vault.save_session_state(session_id, session)

    return {
        "certificate": certificate,
        "face_match": face_match
    }


@app.get("/api/v1/session/{session_id}/download-pdf", tags=["Audit & Decision"])
async def download_kyc_dossier_pdf(session_id: str):
    """Generates and returns official RBI/SEBI compliant vector PDF dossier."""
    session = storage_vault.get_session_state(session_id)
    if not session or "audit_certificate" not in session:
        raise HTTPException(status_code=404, detail="Audit certificate not yet generated for this session")

    certificate = AuditCertificate(**session["audit_certificate"])
    pdf_bytes = generate_kyc_audit_pdf(certificate, session)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="KYC_Dossier_{session_id}.pdf"'
        }
    )


# ==============================================================================
# Phase 5: Image Vault Access (For Officer Review Dashboard)
# ==============================================================================

@app.get("/api/v1/vault/{session_id}/{file_name}", tags=["Vault"])
async def get_vault_file(session_id: str, file_name: str):
    """Serves KYC frames cleanly from local vault or private encrypted S3 bucket."""
    img_bytes = storage_vault.load_image(session_id, file_name)
    if not img_bytes:
        raise HTTPException(status_code=404, detail="File not found in vault")
    return Response(content=img_bytes, media_type="image/jpeg")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
