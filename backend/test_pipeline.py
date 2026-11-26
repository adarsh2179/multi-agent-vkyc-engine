"""
Enterprise Video KYC - Comprehensive Automated Verification Suite (v2.2.0)
Tests all regulatory, security, biometric, occlusion, proxy-strike, track, timeout, and API invariants:
1. Health & Service Readiness (v2.2.0 + 90s Timeout Config)
2. Sovereign Jurisdiction Rejection (GPS outside India -> 403)
3. Dual IP-GPS Verification (Indian GPS + local/clean IP -> 200)
4. Host Agent Randomized Challenge & Photometric Sequence
5. Frozen / Cloned Virtual Camera Burst Rejection (Identical frames -> 400)
6. Eyeglasses / Specs Occlusion Detection Gate (-> 400)
7. Authentic 3-Frame Photometric Strobe Burst & Baseline Retention (-> 200)
8. Nested Bounding Box Sanitization Regression Test ([[ymin, xmin, ymax, xmax]] -> [ymin, xmin, ymax, xmax])
9. Statutory PAN Regex & Verhoeff Checksum Engine
10. Document Type Mismatch Gate (Aadhaar presented on PAN step -> 400) & Back-Side Gate
11. Genuine PAN + Aadhaar Inspection + Face Cropping + CLAHE Biometrics + 3-Band Escalation
12. Session Inactivity Rollback & Physical PII Purge Verification (408/410)
13. Two-Strike Third-Party Proxy Escalation (Strike 1 Warning 400 -> Strike 2 Termination 403)
14. Dual Regulatory Track Routing (Banking RBI skips Signature vs SEBI enforces Signature)
"""

import io
import sys
import time
from pathlib import Path
from unittest.mock import AsyncMock, patch

import cv2
import numpy as np
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
from app.schemas.kyc import (
    DocumentExtractionResult,
    DocumentType,
    SelfieOcclusionResult,
    ForensicFaceAdjudication,
    SignatureVerificationResult,
    FaceMatchResult,
    GeolocationData,
    KYCTrack,
    KYCDecision
)
from app.agents.compliance import validate_pan_structure, validate_verhoeff_checksum, compliance_agent
from app.agents.biometrics import biometrics_agent
from app.agents.document_ocr import _normalize_bbox
from app.core.vision_utils import detect_aadhaar_qr_code, enhance_face_clahe
from app.core.cloud_storage import storage_vault

client = TestClient(app)


def make_synthetic_frame(color=(120, 140, 170), text="ADARSH", seed=1) -> bytes:
    """Generates a deterministic textured camera frame with realistic variance."""
    rng = np.random.default_rng(seed)
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    img[:] = color
    noise = rng.integers(0, 28, img.shape, dtype=np.uint8)
    img = cv2.add(img, noise)
    cv2.circle(img, (320, 220), 70, (190, 170, 150), -1)
    cv2.putText(img, text, (190, 340), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
    _, buf = cv2.imencode(".jpg", img)
    return buf.tobytes()


def run_e2e_kyc_pipeline_test():
    print("==========================================================================")
    print("RUNNING HARDENED MULTI-AGENT VIDEO KYC E2E VERIFICATION SUITE (v2.2.0)")
    print("==========================================================================")

    # 1. Health Probe
    res = client.get("/health")
    assert res.status_code == 200, f"Health check failed: {res.text}"
    assert res.json()["version"] == "2.2.0"
    assert res.json()["step_timeout_seconds"] == 90
    print(f"[PASS] 1. System Health v2.2.0 Ready (Storage: {res.json()['storage_mode']}, Timeout: 90s)")

    # 2. Session Initialization
    res = client.post("/api/v1/session/start", data={"user_full_name": "Adarsh Kumar"})
    assert res.status_code == 200
    session_id = res.json()["session_id"]
    print(f"[PASS] 2. Session Initialized: {session_id}")

    # 3. Sovereign Jurisdiction Rejection Test
    bad_geo_payload = {
        "session_id": session_id,
        "user_full_name": "Adarsh Kumar",
        "geolocation": {"latitude": 51.5074, "longitude": -0.1278, "is_within_jurisdiction": True}
    }
    bad_geo_res = client.post(f"/api/v1/session/{session_id}/consent", json=bad_geo_payload)
    assert bad_geo_res.status_code == 403
    print("[PASS] 3. Sovereign Jurisdiction Enforcement Blocked Non-India Coordinates (HTTP 403)")

    # 4. Valid Indian Consent & Dual IP-GPS Check
    valid_geo_payload = {
        "session_id": session_id,
        "user_full_name": "Adarsh Kumar",
        "geolocation": {"latitude": 19.0760, "longitude": 72.8777, "accuracy_meters": 8.0, "is_within_jurisdiction": True}
    }
    res = client.post(f"/api/v1/session/{session_id}/consent", json=valid_geo_payload)
    assert res.status_code == 200
    assert res.json()["geolocation"]["ip_country_code"] == "IN"
    print("[PASS] 4. Dual IP-GPS Verification Passed inside India")

    # 5. Randomized Challenge & Photometric Sequence
    chal_res = client.get(f"/api/v1/session/{session_id}/challenge")
    assert chal_res.status_code == 200
    assert chal_res.json()["step_timeout_seconds"] == 90
    print(f"[PASS] 5. Host Agent Challenge Issued: {chal_res.json()['action_type']} (90s Step Timer)")

    # 6. Anti-Spoof Test: Frozen / Cloned Burst Rejection
    clone_frame = make_synthetic_frame(color=(120, 140, 170), text="CLONE", seed=42)
    clone_files = [
        ("frames", ("f1.jpg", io.BytesIO(clone_frame), "image/jpeg")),
        ("frames", ("f2.jpg", io.BytesIO(clone_frame), "image/jpeg")),
        ("frames", ("f3.jpg", io.BytesIO(clone_frame), "image/jpeg")),
    ]
    clone_res = client.post(f"/api/v1/session/{session_id}/verify-liveness", files=clone_files)
    assert clone_res.status_code == 400
    assert "Static Replay" in clone_res.json()["detail"]
    print("[PASS] 6. Frozen / Cloned Virtual Camera Burst Rejected (HTTP 400)")

    # 7. Eyeglasses / Specs Occlusion Rejection Test
    f_base = make_synthetic_frame(color=(110, 120, 130), text="LIVE", seed=10)
    f_cyan = make_synthetic_frame(color=(195, 175, 115), text="LIVE", seed=11)
    f_amber = make_synthetic_frame(color=(105, 145, 210), text="LIVE", seed=12)

    burst_files = [
        ("frames", ("b0.jpg", io.BytesIO(f_base), "image/jpeg")),
        ("frames", ("b1.jpg", io.BytesIO(f_cyan), "image/jpeg")),
        ("frames", ("b2.jpg", io.BytesIO(f_amber), "image/jpeg")),
    ]
    specs_mock = SelfieOcclusionResult(
        clear_unobstructed_face=False,
        wearing_eyeglasses_or_sunglasses=True,
        reason="Applicant wearing eyeglasses"
    )
    with patch("app.agents.document_ocr.document_agent.inspect_selfie_occlusion", new=AsyncMock(return_value=specs_mock)):
        specs_res = client.post(f"/api/v1/session/{session_id}/verify-liveness", files=burst_files)
        assert specs_res.status_code == 400, f"Expected 400 for specs, got {specs_res.status_code}"
        assert "Eyeglasses / Specs Detected" in specs_res.json()["detail"]
    print("[PASS] 7. Eyeglasses / Specs Occlusion Gate Rejected Frame (HTTP 400)")

    # 8. Authentic Unobstructed Two-Phase Liveness (Challenge Frame + Frontal Burst)
    chal_motion_frame = make_synthetic_frame(color=(135, 115, 140), text="CHAL_TURN", seed=19)
    clear_mock = SelfieOcclusionResult(clear_unobstructed_face=True)
    burst_files_2 = [
        ("frames", ("b0.jpg", io.BytesIO(f_base), "image/jpeg")),
        ("frames", ("b1.jpg", io.BytesIO(f_cyan), "image/jpeg")),
        ("frames", ("b2.jpg", io.BytesIO(f_amber), "image/jpeg")),
        ("challenge_frame", ("chal.jpg", io.BytesIO(chal_motion_frame), "image/jpeg")),
    ]
    with patch("app.agents.document_ocr.document_agent.inspect_selfie_occlusion", new=AsyncMock(return_value=clear_mock)):
        burst_res = client.post(f"/api/v1/session/{session_id}/verify-liveness", files=burst_files_2)
        assert burst_res.status_code == 200, f"Valid burst failed: {burst_res.text}"
        telem = burst_res.json()["telemetry"]
        assert telem["frames_evaluated"] == 3
        assert telem["challenge_motion_mse"] > 0.05

    # 8B. Frontal Pose Gate Regression Test (Rejects Sideways Reference Portrait)
    sideways_pose_mock = {"face_detected": True, "is_frontal": False, "yaw_asymmetry": 0.72, "roll_deg": 4.0, "nose_x_norm": 0.65}
    with patch("app.agents.biometrics.biometrics_agent.evaluate_frontal_pose", return_value=sideways_pose_mock):
        side_res = client.post(
            f"/api/v1/session/{session_id}/verify-liveness",
            files=[
                ("frames", ("b0.jpg", io.BytesIO(f_base), "image/jpeg")),
                ("frames", ("b1.jpg", io.BytesIO(f_cyan), "image/jpeg")),
                ("frames", ("b2.jpg", io.BytesIO(f_amber), "image/jpeg")),
            ]
        )
        assert side_res.status_code == 400
        assert "Head Not Centered" in side_res.json()["detail"]
    print(f"[PASS] 8. Two-Phase Liveness Passed (IQA: {telem['best_frame_iqa']}) & Sideways Reference Gate Verified")

    # 9. Nested BBox Normalization Regression Test + PAN/Verhoeff Checksum
    assert _normalize_bbox([[411, 557, 580, 632]]) == [411, 557, 580, 632]
    assert _normalize_bbox([400.4, 303.7, 528.1, 368.9]) == [400, 304, 528, 369]
    assert validate_pan_structure("ABCPE1234F") is True
    assert validate_pan_structure("ABCDE1234F") is False
    assert validate_verhoeff_checksum("234123412346") is True
    assert validate_verhoeff_checksum("234123412345") is False
    print("[PASS] 9. Nested Bounding Box Sanitizer, PAN Regex & Verhoeff Checksum Validated")

    # 10. Document Type Mismatch Gate & Valid Document Inspection
    mock_aadhaar = DocumentExtractionResult(
        document_type=DocumentType.AADHAAR_CARD,
        is_valid_id=True,
        is_tampered_or_photocopied=False,
        tamper_confidence=0.05,
        full_name="ADARSH KUMAR",
        id_number_masked="XXXX-XXXX-9012",
        date_of_birth="1998-05-14",
        face_detected_on_card=True,
        face_bounding_box=[150, 280, 850, 720],
        qr_code_detected=True,
    )

    with patch("app.agents.document_ocr.document_agent.analyze_document", new=AsyncMock(return_value=mock_aadhaar)):
        mismatch_res = client.post(
            f"/api/v1/session/{session_id}/upload-document",
            data={"document_type": "PAN_CARD"},
            files={"document_file": ("card.jpg", io.BytesIO(f_base), "image/jpeg")}
        )
        assert mismatch_res.status_code == 400
        assert "Document Type Mismatch" in mismatch_res.json()["detail"]

    # 10A. Back-Side Orientation Enforcement Gate (Rejects Back Side of Aadhaar/PAN without Photo)
    mock_aadhaar_back = DocumentExtractionResult(
        document_type=DocumentType.AADHAAR_CARD,
        card_side="BACK",
        is_valid_id=True,
        is_tampered_or_photocopied=False,
        tamper_confidence=0.05,
        full_name=None,
        id_number_masked=None,
        face_detected_on_card=False,
        face_bounding_box=None,
        qr_code_detected=True
    )
    with patch("app.agents.document_ocr.document_agent.analyze_document", new=AsyncMock(return_value=mock_aadhaar_back)):
        back_res = client.post(
            f"/api/v1/session/{session_id}/upload-document",
            data={"document_type": "AADHAAR_CARD"},
            files={"document_file": ("aadhaar_back.jpg", io.BytesIO(f_base), "image/jpeg")}
        )
        assert back_res.status_code == 400, f"Expected 400 for back side, got {back_res.status_code}"
        assert "Back Side of Card Detected" in back_res.json()["detail"]

    mock_pan_valid = DocumentExtractionResult(
        document_type=DocumentType.PAN_CARD,
        is_valid_id=True,
        is_tampered_or_photocopied=False,
        tamper_confidence=0.03,
        full_name="ADARSH KUMAR",
        id_number_masked="ABCPE1234F",
        date_of_birth="1998-05-14",
        face_detected_on_card=True,
        face_bounding_box=[150, 280, 850, 720]
    )
    with patch("app.agents.document_ocr.document_agent.analyze_document", new=AsyncMock(return_value=mock_pan_valid)):
        pan_res = client.post(
            f"/api/v1/session/{session_id}/upload-document",
            data={"document_type": "PAN_CARD"},
            files={"document_file": ("pan.jpg", io.BytesIO(f_base), "image/jpeg")}
        )
        assert pan_res.status_code == 200

    with patch("app.agents.document_ocr.document_agent.analyze_document", new=AsyncMock(return_value=mock_aadhaar)):
        aad_res = client.post(
            f"/api/v1/session/{session_id}/upload-document",
            data={"document_type": "AADHAAR_CARD"},
            files={"document_file": ("aadhaar.jpg", io.BytesIO(f_base), "image/jpeg")}
        )
        assert aad_res.status_code == 200
    print("[PASS] 10. Document Mismatch Gate & Genuine PAN/Aadhaar Extraction Succeeded")

    # 11. CLAHE Biometrics Discrimination + Final Audit & Vector PDF
    crop_a = cv2.imdecode(np.frombuffer(f_base, np.uint8), cv2.IMREAD_COLOR)[120:320, 220:420]
    same_match = biometrics_agent.calculate_face_match(crop_a, enhance_face_clahe(crop_a))
    diff_match = biometrics_agent.calculate_face_match(crop_a, 255 - crop_a)
    assert same_match.similarity_score > diff_match.similarity_score

    drift_mock_11 = ForensicFaceAdjudication(
        anatomical_match_consistent=True,
        explainable_appearance_drift=True,
        drift_factors=["synthetic_lighting"],
        forensic_notes="Consistent synthetic geometry routed for test sign-off."
    )
    with patch("app.agents.document_ocr.document_agent.adjudicate_face_comparison", new=AsyncMock(return_value=drift_mock_11)):
        audit_res = client.post(f"/api/v1/session/{session_id}/finalize-audit")
    assert audit_res.status_code == 200
    cert = audit_res.json()["certificate"]
    assert cert["kyc_track"] == KYCTrack.BANKING_RBI_VCIP.value
    assert cert["signature_verified"] is None
    assert cert["decision"] in (KYCDecision.AUTO_APPROVED.value, KYCDecision.MANUAL_REVIEW.value)
    assert cert["selfie_url"] and cert["id_face_crop_url"]

    pdf_res = client.get(f"/api/v1/session/{session_id}/download-pdf")
    assert pdf_res.status_code == 200 and pdf_res.content.startswith(b"%PDF")
    print(f"[PASS] 11. Audit Decision: {cert['decision']} (Risk: {cert['risk_score']}) | PDF: {len(pdf_res.content)} bytes")

    # 11B. RBI Section 18 3-Band Routing: Borderline Appearance Drift -> MANUAL_REVIEW vs Imposter -> REJECTED
    geo_in = GeolocationData(latitude=19.0760, longitude=72.8777, ip_country_code="IN", is_within_jurisdiction=True)
    drift_match = FaceMatchResult(
        is_match=False, similarity_score=60.8, distance_metric=0.71,
        threshold_applied=75.0, confidence_level="LOW", matcher_engine="OPENCV_SFACE_128D_YUNET"
    )
    drift_forensics = ForensicFaceAdjudication(
        anatomical_match_consistent=True,
        explainable_appearance_drift=True,
        drift_factors=["baldness_or_hairstyle", "faded_lamination"],
        forensic_notes="Consistent inter-pupillary and nasal proportions despite hair loss and faded ID glare."
    )
    drift_cert = compliance_agent.cross_check_and_audit(
        session_id="VKYC-DRIFT-TEST", user_declared_name="Adarsh Kumar", geolocation=geo_in,
        pan_result=mock_pan_valid, aadhaar_result=mock_aadhaar,
        face_match_result=drift_match, forensic_adjudication=drift_forensics
    )
    assert drift_cert.decision == KYCDecision.MANUAL_REVIEW, f"Expected MANUAL_REVIEW, got {drift_cert.decision}"

    imposter_forensics = ForensicFaceAdjudication(
        anatomical_match_consistent=False,
        explainable_appearance_drift=False,
        forensic_notes="Different nasal bridge and eye socket geometry."
    )
    imposter_cert = compliance_agent.cross_check_and_audit(
        session_id="VKYC-IMPOSTER-TEST", user_declared_name="Adarsh Kumar", geolocation=geo_in,
        pan_result=mock_pan_valid, aadhaar_result=mock_aadhaar,
        face_match_result=drift_match, forensic_adjudication=imposter_forensics
    )
    assert imposter_cert.decision == KYCDecision.REJECTED
    print("[PASS] 11B. RBI 3-Band Maker-Checker Routing Verified (Appearance Drift -> MANUAL_REVIEW | Imposter -> REJECTED)")

    # 12. Inactivity Rollback & Physical Vault Purge Test
    vault_dir = Path("storage/vault") / session_id
    assert vault_dir.exists()
    rb_res = client.post(f"/api/v1/session/{session_id}/rollback", data={"reason": "90s timer expired"})
    assert rb_res.status_code == 200
    assert rb_res.json()["status"] == "rolled_back"
    assert not vault_dir.exists(), "Temporary vault folder was not purged on rollback!"

    # Subsequent API call on rolled-back session must return 410 Gone
    post_rb = client.get(f"/api/v1/session/{session_id}/challenge")
    assert post_rb.status_code == 410

    # Server-side 90s timeout enforcement check on fresh session
    s2 = client.post("/api/v1/session/start", data={"user_full_name": "Timeout User"}).json()["session_id"]
    st = storage_vault.get_session_state(s2)
    st["step_started_at"] = time.time() - 120  # Simulate 120s elapsed
    storage_vault.save_session_state(s2, st)
    timeout_res = client.get(f"/api/v1/session/{s2}/challenge")
    assert timeout_res.status_code == 408
    print("[PASS] 12. Inactivity Rollback Purged Vault Artifacts & Enforced HTTP 408/410")

    # 13. Two-Strike Third-Party Proxy Escalation Test
    s_proxy = client.post(
        "/api/v1/session/start",
        data={"user_full_name": "Proxy Test", "kyc_track": "BANKING_RBI_VCIP"},
    ).json()["session_id"]
    proxy_consent = client.post(
        f"/api/v1/session/{s_proxy}/consent",
        json={
            "session_id": s_proxy,
            "user_full_name": "Proxy Test",
            "kyc_track": "BANKING_RBI_VCIP",
            "geolocation": {"latitude": 19.0760, "longitude": 72.8777, "is_within_jurisdiction": True},
        },
    )
    assert proxy_consent.status_code == 200

    proxy_burst = [
        ("frames", ("b0.jpg", io.BytesIO(f_base), "image/jpeg")),
        ("frames", ("b1.jpg", io.BytesIO(f_cyan), "image/jpeg")),
        ("frames", ("b2.jpg", io.BytesIO(f_amber), "image/jpeg")),
        ("challenge_frame", ("chal.jpg", io.BytesIO(chal_motion_frame), "image/jpeg")),
    ]
    with patch("app.agents.biometrics.biometrics_agent.count_prominent_live_faces", return_value=2), \
         patch("app.agents.document_ocr.document_agent.inspect_selfie_occlusion", new=AsyncMock(return_value=clear_mock)):
        strike1 = client.post(f"/api/v1/session/{s_proxy}/verify-liveness", files=proxy_burst)
        assert strike1.status_code == 400, f"Expected 400 on Strike 1, got {strike1.status_code}: {strike1.text}"
        assert "Strike 1 of 2" in strike1.json()["detail"]

        proxy_burst_2 = [
            ("frames", ("b0.jpg", io.BytesIO(f_base), "image/jpeg")),
            ("frames", ("b1.jpg", io.BytesIO(f_cyan), "image/jpeg")),
            ("frames", ("b2.jpg", io.BytesIO(f_amber), "image/jpeg")),
            ("challenge_frame", ("chal.jpg", io.BytesIO(chal_motion_frame), "image/jpeg")),
        ]
        strike2 = client.post(f"/api/v1/session/{s_proxy}/verify-liveness", files=proxy_burst_2)
        assert strike2.status_code == 403, f"Expected 403 on Strike 2, got {strike2.status_code}: {strike2.text}"
        assert "SESSION TERMINATED" in strike2.json()["detail"]

    assert not (Path("storage/vault") / s_proxy).exists(), "Vault artifacts must be purged on Strike 2!"
    assert client.get(f"/api/v1/session/{s_proxy}/challenge").status_code == 403
    print("[PASS] 13. Two-Strike Proxy Escalation Verified (Strike 1 -> 400 Warning | Strike 2 -> 403 Terminated & Purged)")

    # 14. Capital Markets (SEBI / CKYC / KRA) Track Mandatory Specimen Signature Test
    sebi_start = client.post(
        "/api/v1/session/start",
        data={"user_full_name": "Adarsh Kumar", "kyc_track": "CAPITAL_MARKETS_SEBI"},
    )
    assert sebi_start.status_code == 200
    assert sebi_start.json()["signature_required"] is True
    s_sebi = sebi_start.json()["session_id"]

    assert client.post(
        f"/api/v1/session/{s_sebi}/consent",
        json={
            "session_id": s_sebi,
            "user_full_name": "Adarsh Kumar",
            "kyc_track": "CAPITAL_MARKETS_SEBI",
            "geolocation": {"latitude": 19.0760, "longitude": 72.8777, "is_within_jurisdiction": True},
        },
    ).status_code == 200

    sebi_burst = [
        ("frames", ("b0.jpg", io.BytesIO(f_base), "image/jpeg")),
        ("frames", ("b1.jpg", io.BytesIO(f_cyan), "image/jpeg")),
        ("frames", ("b2.jpg", io.BytesIO(f_amber), "image/jpeg")),
        ("challenge_frame", ("chal.jpg", io.BytesIO(chal_motion_frame), "image/jpeg")),
    ]
    with patch("app.agents.document_ocr.document_agent.inspect_selfie_occlusion", new=AsyncMock(return_value=clear_mock)):
        assert client.post(f"/api/v1/session/{s_sebi}/verify-liveness", files=sebi_burst).status_code == 200

    with patch("app.agents.document_ocr.document_agent.analyze_document", new=AsyncMock(return_value=mock_pan_valid)):
        assert client.post(
            f"/api/v1/session/{s_sebi}/upload-document",
            data={"document_type": "PAN_CARD"},
            files={"document_file": ("pan.jpg", io.BytesIO(f_base), "image/jpeg")},
        ).status_code == 200

    with patch("app.agents.document_ocr.document_agent.analyze_document", new=AsyncMock(return_value=mock_aadhaar)):
        assert client.post(
            f"/api/v1/session/{s_sebi}/upload-document",
            data={"document_type": "AADHAAR_CARD"},
            files={"document_file": ("aadhaar.jpg", io.BytesIO(f_base), "image/jpeg")},
        ).status_code == 200

    sig_mock = SignatureVerificationResult(
        is_valid_signature=True,
        matches_pan_signature=True,
        signature_confidence=0.92,
        capture_mode="CANVAS_PAD",
        notes="Clean specimen signature consistent with PAN holder style.",
    )
    with patch("app.agents.document_ocr.document_agent.verify_specimen_signature", new=AsyncMock(return_value=sig_mock)):
        sig_res = client.post(
            f"/api/v1/session/{s_sebi}/upload-signature",
            data={"capture_mode": "CANVAS_PAD"},
            files={"signature_file": ("sig.jpg", io.BytesIO(f_base), "image/jpeg")},
        )
        assert sig_res.status_code == 200, f"Signature upload failed: {sig_res.text}"
        assert sig_res.json()["is_valid_signature"] is True
        assert sig_res.json()["signature_url"]

    with patch("app.agents.document_ocr.document_agent.adjudicate_face_comparison", new=AsyncMock(return_value=drift_mock_11)):
        sebi_audit = client.post(f"/api/v1/session/{s_sebi}/finalize-audit")
        assert sebi_audit.status_code == 200
        sebi_cert = sebi_audit.json()["certificate"]
        assert sebi_cert["kyc_track"] == KYCTrack.CAPITAL_MARKETS_SEBI.value
        assert sebi_cert["signature_verified"] is True
        assert sebi_cert["signature_url"]
        assert client.get(f"/api/v1/session/{s_sebi}/download-pdf").content.startswith(b"%PDF")

    print("[PASS] 14. Dual Track Enforcement Verified (Banking RBI skips Signature | SEBI validates Signature + PDF)")

    print("==========================================================================")
    print("ALL 14 HARDENED ENTERPRISE VIDEO KYC TESTS PASSED SUCCESSFULLY!")
    print("==========================================================================")


if __name__ == "__main__":
    run_e2e_kyc_pipeline_test()
