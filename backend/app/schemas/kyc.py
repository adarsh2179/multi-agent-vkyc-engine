"""
Enterprise Video KYC Platform - Core Data Contracts & Schemas
Compliant with RBI V-CIP Master Direction (Section 18), SEBI KRA/CKYC, & UIDAI Guidelines.
"""

from datetime import datetime
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class KYCTrack(str, Enum):
    """Regulatory KYC workflow profiles determining mandatory verification steps."""
    BANKING_RBI_VCIP = "BANKING_RBI_VCIP"        # RBI Section 18: Selfie + PAN + Aadhaar (Signature skipped)
    CAPITAL_MARKETS_SEBI = "CAPITAL_MARKETS_SEBI"  # SEBI/CKYC: Selfie + PAN + Aadhaar + Signature required


class KYCStep(str, Enum):
    """Represents the linear progression of a Video KYC session."""
    INITIATED = "INITIATED"
    CONSENT_GRANTED = "CONSENT_GRANTED"
    GEO_VERIFIED = "GEO_VERIFIED"
    LIVENESS_PASSED = "LIVENESS_PASSED"
    PAN_VERIFIED = "PAN_VERIFIED"
    AADHAAR_VERIFIED = "AADHAAR_VERIFIED"
    SIGNATURE_VERIFIED = "SIGNATURE_VERIFIED"
    DECISION_GENERATED = "DECISION_GENERATED"
    COMPLETED = "COMPLETED"
    ROLLED_BACK = "ROLLED_BACK"
    TERMINATED = "TERMINATED"
    FAILED = "FAILED"


class KYCDecision(str, Enum):
    """Final automated regulatory compliance decisions (RBI 3-Band Maker-Checker Model)."""
    AUTO_APPROVED = "AUTO_APPROVED"
    MANUAL_REVIEW = "MANUAL_REVIEW"
    REJECTED = "REJECTED"


class DocumentType(str, Enum):
    """Supported identity document types."""
    PAN_CARD = "PAN_CARD"
    AADHAAR_CARD = "AADHAAR_CARD"
    PASSPORT = "PASSPORT"
    DRIVING_LICENSE = "DRIVING_LICENSE"
    UNKNOWN = "UNKNOWN"


class GeolocationData(BaseModel):
    """Dual IP-GPS sovereign geolocation schema under RBI V-CIP Section 18."""
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    accuracy_meters: Optional[float] = None
    ip_address: Optional[str] = None
    ip_country_code: Optional[str] = None
    ip_city: Optional[str] = None
    ip_isp: Optional[str] = None
    vpn_or_proxy_detected: bool = False
    ip_gps_distance_km: Optional[float] = None
    is_within_jurisdiction: bool = True


class ConsentPayload(BaseModel):
    """Customer electronic consent record with timestamp for audit trail."""
    session_id: str
    user_full_name: str
    kyc_track: KYCTrack = KYCTrack.BANKING_RBI_VCIP
    consent_statement: str = Field(
        default="I hereby authorize the video-based identity verification and processing of my biometric and document data."
    )
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    geolocation: GeolocationData


class SelfieOcclusionResult(BaseModel):
    """Evaluated on live selfie frames to catch specs, masks, caps, and spoofs."""
    clear_unobstructed_face: bool = True
    wearing_eyeglasses_or_sunglasses: bool = False
    wearing_mask_or_cap: bool = False
    multiple_people_visible: bool = False
    is_screen_or_photo_spoof: bool = False
    reason: Optional[str] = None


class ForensicFaceAdjudication(BaseModel):
    """Craniofacial forensic assessment separating appearance drift from imposters."""
    anatomical_match_consistent: bool = True
    explainable_appearance_drift: bool = False
    drift_factors: List[str] = Field(default_factory=list)
    forensic_notes: Optional[str] = None


class SignatureVerificationResult(BaseModel):
    """Evaluates SEBI/CKYC specimen signature legibility and stroke consistency against PAN."""
    is_valid_signature: bool = True
    matches_pan_signature: bool = True
    signature_confidence: float = Field(0.85, ge=0.0, le=1.0)
    capture_mode: str = "CANVAS_PAD"  # 'CANVAS_PAD' or 'LIVE_PAPER_CAMERA'
    signature_url: Optional[str] = None
    notes: Optional[str] = None


class LivenessChallenge(BaseModel):
    """Randomized active challenge + photometric strobe sequence + step TTL."""
    challenge_id: str
    action_type: str
    target_value: Optional[str] = None
    strobe_sequence: List[str] = Field(default_factory=lambda: ["BASELINE", "CYAN", "AMBER"])
    step_timeout_seconds: int = 90
    expires_at_epoch: float


class LivenessResult(BaseModel):
    """Evaluated by Edge-Client burst and verified by Biometrics/Vision Core."""
    is_live: bool
    frames_evaluated: int = 1
    selected_frame_iqa: float = 0.0
    temporal_motion_mse: float = 0.0
    photometric_reflection_score: float = Field(0.0, ge=0.0, le=1.0)
    moire_peak_ratio: float = 0.0
    tamper_anti_spoofing_score: float = Field(..., ge=0.0, le=1.0)
    live_selfie_s3_url: Optional[str] = None


class FaceMatchResult(BaseModel):
    """Result of 1:1 biometric comparison between live selfie and ID card photo."""
    is_match: bool
    similarity_score: float = Field(..., ge=0.0, le=100.0)
    distance_metric: float
    threshold_applied: float
    confidence_level: str
    clahe_enhanced: bool = True
    matcher_engine: str = "OPENCV_SFACE_128D_YUNET"
    raw_cosine_score: Optional[float] = None


class DocumentExtractionResult(BaseModel):
    """Extracted by Gemini Multimodal Vision Agent with automated PII masking."""
    document_type: DocumentType
    card_side: str = "FRONT"
    is_valid_id: bool
    is_tampered_or_photocopied: bool
    tamper_confidence: float = Field(..., ge=0.0, le=1.0)
    full_name: Optional[str] = None
    id_number_masked: Optional[str] = None
    date_of_birth: Optional[str] = None
    face_detected_on_card: bool = False
    face_bounding_box: Optional[List[int]] = None
    extra_live_person_in_frame: bool = False
    qr_code_detected: bool = False
    id_checksum_valid: bool = True
    extracted_metadata: Dict[str, Any] = Field(default_factory=dict)
    document_image_s3_url: Optional[str] = None
    cropped_face_s3_url: Optional[str] = None


class VerificationCrossCheck(BaseModel):
    """Comparison matrix across User Account vs PAN vs Aadhaar."""
    name_match_score: float = Field(..., ge=0.0, le=100.0)
    dob_match: bool
    face_match_passed: bool
    geo_compliance_passed: bool
    overall_risk_score: float = Field(..., ge=0.0, le=100.0)


class AuditCertificate(BaseModel):
    """Tamper-evident legal audit certificate required by banking and SEBI regulators."""
    certificate_id: str
    session_id: str
    kyc_track: KYCTrack = KYCTrack.BANKING_RBI_VCIP
    issued_at: datetime = Field(default_factory=datetime.utcnow)
    decision: KYCDecision
    risk_score: float = Field(0.0, ge=0.0, le=100.0)
    reasons: List[str]
    user_name: str
    masked_pan: Optional[str] = None
    masked_aadhaar: Optional[str] = None
    biometric_similarity: float
    matcher_engine: str = "OPENCV_SFACE_128D_YUNET"
    signature_verified: Optional[bool] = None
    signature_url: Optional[str] = None
    geolocation: GeolocationData
    anti_spoof_telemetry: Dict[str, Any] = Field(default_factory=dict)
    selfie_url: Optional[str] = None
    id_face_crop_url: Optional[str] = None
    sha256_digital_signature: str
