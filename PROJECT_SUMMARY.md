# Project Summary: Enterprise Multi-Agent Video KYC and Biometric Anti-Spoofing Platform

## 1. Project Overview and Objective

This project implements a production-grade, regulatory-compliant Video-based Customer Identification Process (V-CIP) platform built specifically around the statutory rules of the Reserve Bank of India (RBI Master Direction on Know Your Customer, Section 18), Prevention of Money Laundering Rules (Rule 9A), and the Aadhaar Privacy Framework issued by UIDAI.

Unlike generic LLM wrappers or single-call document OCR prototypes, this platform operates as an end-to-end financial verification pipeline combining four specialized autonomous agents, real-time Presentation Attack Detection (PAD), deterministic biometric feature matching, and cryptographic audit reporting—engineered to run within zero-cost cloud infrastructure tiers.

---

## 2. End-to-End Engineering Evolution (From Initial Prototype to Hardened Architecture)

The engineering lifecycle of this project followed strict systems design principles, iteratively eliminating security loopholes and production bottlenecks:

### Stage 1: Core Multi-Agent Orchestration and State Machine
- Established strict linear workflow progression (`INITIATED` -> `CONSENT_GRANTED` -> `GEO_VERIFIED` -> `LIVENESS_PASSED` -> `PAN_VERIFIED` -> `AADHAAR_VERIFIED` -> `DECISION_GENERATED`).
- Enforced server-side state validation inside `OrchestratorAgent` so users cannot skip biometric liveness or upload out-of-order identity documents.

### Stage 2: Strict Live-Capture Enforcement and Adaptive Quality Handling
- Eliminated pre-saved file uploads from the user interface to prevent identity fraud through downloaded or forged gallery photos.
- Removed overly aggressive hardcoded Laplacian blur gates that disproportionately reject legitimate users on budget smartphone cameras or in uneven room lighting, replacing them with composite Image Quality Assessment (IQA) and adaptive contrast processing.
- Built step-specific viewport guides: a 3:4 Vertical Oval Mask for live biometric capture and an ISO/IEC 7810 ID-1 Horizontal Frame for physical PAN and Aadhaar presentation.

### Stage 3: Zero-Mock Genuine Multimodal Forensics and Mismatch Rejection
- Replaced early fallback stubs with real multimodal vision inspection powered by Google Gemini (`gemini-3.5-flash-lite`) via strict JSON schema constraints.
- Built a hard Document Type Mismatch Gate in the API layer: presenting an Aadhaar card during the PAN verification step triggers an immediate rejection rather than blindly accepting the frame.
- Removed hardcoded biometric match scores and wired real pixel-level comparison between the captured selfie and the extracted cardholder portrait.

### Stage 4: Hardening Against Real-World Spoofing and Enterprise Loopholes ($0 Budget)
To address real-world production attack vectors without paid third-party SDKs, seven major architectural upgrades were implemented:
1. **Photometric Screen Color Reflection and 3-Frame Temporal Burst (`CameraOverlay.jsx`, `vision_utils.py`)**:
   During live facial capture, the interface executes a 3-frame burst across a rapid Cyan (`#00E5FF`) and Amber (`#FF3D00`) screen illumination strobe. The backend computes inter-frame Mean Squared Error (MSE) to reject byte-identical frozen virtual cameras (OBS / replay buffers) and measures color temperature shifts across the central facial ROI.
2. **2D Fast Fourier Transform (FFT) Screen Replay Detection (`vision_utils.py`)**:
   Analyzes high-frequency spectral peaks in the 2D Fourier transform to identify periodic sub-pixel moire grids emitted by digital screens.
3. **Temporal Image Quality Assessment (IQA) Ensembling (`vision_utils.py`)**:
   Evaluates sharpness, brightness balance, and dynamic contrast across all burst frames, automatically selecting the cleanest keyframe for biometric storage.
4. **Dual Server-Side IP and Client GPS Cross-Verification (`compliance.py`, `main.py`)**:
   Verifies browser W3C coordinates against India's sovereign bounding box (Latitude 8.0 to 37.5 N; Longitude 68.0 to 97.5 E) while simultaneously resolving the public IP address server-side (`ip-api.com`) to detect VPNs, data-center proxies, and out-of-country spoofing.
5. **CLAHE Contrast Normalization for Aged ID Portraits (`vision_utils.py`, `biometrics.py`)**:
   Applies LAB-space Contrast Limited Adaptive Histogram Equalization (CLAHE) to enhance faded, low-resolution 150-DPI dot-matrix PAN and Aadhaar portraits prior to 1:1 biometric comparison.
6. **Statutory PAN Regex, Aadhaar QR Detection, and Verhoeff Checksum (`vision_utils.py`, `compliance.py`)**:
   Integrates multi-pass OpenCV QR detection for Aadhaar cards alongside strict Income Tax PAN syntax validation (`^[A-Z]{3}[ABCFGHLJPTF][A-Z][0-9]{4}[A-Z]$`) and the UIDAI Verhoeff checksum algorithm.
7. **DynamoDB Float-Safe Serialization and AWS CloudFormation (`cloud_storage.py`, `infra/cloudformation.yaml`)**:
   Hardened the AWS storage adapter with recursive `float` to `Decimal` serialization for DynamoDB, 24-hour TTL hygiene, AES-256 S3 encryption at rest, and a complete Infrastructure-as-Code template targeting AWS Free Tier resources.

### Stage 5: Real-World Hardware Camera, Occlusion, and Inactivity Hardening
- **Eyeglasses / Specs and Obstruction Rejection (`document_ocr.py`, `main.py`)**: Added multimodal occlusion forensics on live selfie captures (`inspect_selfie_occlusion`) to detect eyeglasses, spectacles, sunglasses, caps, face masks, or multiple faces, instructing the user to remove obstructions and recapture.
- **90-Second Inactivity Timer and Atomic Rollback (`orchestrator.py`, `cloud_storage.py`, `App.jsx`)**: Implemented synchronized frontend and server-side step timers. If a user leaves a verification step idle beyond 90 seconds, the system triggers an automatic rollback (`HTTP 408` / `/rollback`) that purges temporary selfies and ID captures from storage.
- **On-Demand Camera Lifecycle with Freeze and Laser Scan (`CameraOverlay.jsx`)**: Eliminated continuous background webcam streaming. The hardware camera remains off in standby until opened, turns off immediately upon capture, and displays a laser scan overlay over the frozen snapshot during AI inspection.
- **Multimodal Bounding Box Sanitization (`document_ocr.py`)**: Fixed nested-array and floating-point bounding-box variations returned by vision models during live PAN card scans via `_normalize_bbox`.
- **Side-by-Side Biometric Visual Comparison (`AuditCertificateView.jsx`)**: Embedded the live reference selfie alongside the extracted ID card portrait directly in the Audit Certificate view.

### Stage 6: Cross-Age / Hair-Invariant 128-D Neural Biometrics and RBI Maker-Checker Routing
- **5-Landmark Affine Alignment & SFace 128-D ResNet Embeddings (`biometrics.py`, `vision_utils.py`)**: Integrated OpenCV `FaceDetectorYN` (YuNet) + `FaceRecognizerSF` (SFace) ONNX models alongside percentile lamination-glare restoration (`enhance_faded_card_portrait`). Faces are aligned strictly on the 5 eye/nose/mouth landmarks to eliminate scalp/hair, baldness, beards, walls, and clothing from embedding vectors.
- **Craniofacial Forensic Drift Adjudication & RBI 3-Band Escalation (`document_ocr.py`, `compliance.py`)**: Implemented RBI V-CIP Section 18 compliant 3-band routing (`AUTO_APPROVED` / `MANUAL_REVIEW` / `REJECTED`). Borderline embedding variance (`35%–74.9%`) caused by hair loss, aging, or faded card prints triggers an anatomical forensic check and escalates cleanly to `MANUAL_REVIEW` for Authorized Officer Maker-Checker sign-off rather than falsely rejecting legitimate cardholders.

### Stage 7: Front/Back Orientation Classification and Mandatory Card Portrait Gate
- **Card Side Detection & Upload-Time Portrait Verification (`schemas/kyc.py`, `document_ocr.py`, `main.py`, `CameraOverlay.jsx`)**: Extended document inspection to classify `card_side` (`FRONT` vs `BACK`) and verify extractable portrait presence (with YuNet backup detection) before advancing past any document step. If an applicant accidentally presents the reverse side of a PAN or Aadhaar card (address/helpline side without a portrait), the system rejects immediately with `HTTP 400` (`Back Side of Card Detected`) and keeps them on the capture step to flip and retake cleanly instead of allowing an empty portrait through to reject the KYC at final audit.

### Stage 8: Decoupled Two-Phase Liveness and 5-Landmark Frontal Pose Symmetry Gate
- **Separating Active Motion Challenges from Frontal Biometric Reference Capture (`biometrics.py`, `main.py`, `CameraOverlay.jsx`, `App.jsx`)**: Eliminated side-profile degradation caused by capturing reference selfies during head-turn challenges. The UI guides the applicant through Sub-Step 1 (Active Challenge capture) followed immediately by Sub-Step 2 (Straight-Ahead `0 deg` Frontal Portrait + Photometric Strobe Burst). The backend enforces `evaluate_frontal_pose` using YuNet 5-landmark eye-to-nose symmetry so `reference_selfie.jpg` is strictly `0 deg` frontal to align cleanly with frontal PAN and Aadhaar card photos, while verifying dynamic motion disparity against the challenge frame. Cleared pre-filled default placeholder text on the Consent form so applicants enter their exact legal name matching their IDs.

### Stage 9: Regulatory Dual-Track Routing (RBI V-CIP vs SEBI Specimen Signature) & Two-Strike Proxy Termination
- **Track Selection Before Onboarding (`schemas/kyc.py`, `App.jsx`, `SignatureStep.jsx`, `compliance.py`, `pdf_generator.py`)**: Introduced selectable compliance modes before starting KYC: `BANKING_RBI_VCIP` (RBI Master Direction Section 18, where live selfie + PAN + Aadhaar suffice and the signature step is skipped) vs `CAPITAL_MARKETS_SEBI` (SEBI / CKYC / KRA, which enforces a dedicated Specimen Signature step via HTML5 Canvas Pad or live white-paper camera capture and verifies ink consistency against the PAN Card signature).
- **Two-Strike Third-Party Proxy Escalation (`orchestrator.py`, `biometrics.py`, `document_ocr.py`, `main.py`)**: Upgraded single-step multi-face blocking to stateful Two-Strike Enforcement across live biometrics, document scans, and paper signature capture (`count_prominent_live_faces` filtering small printed card faces + Gemini proxy flags). Strike 1 issues a warning rejecting the frame (`HTTP 400`), while Strike 2 immediately terminates the session (`HTTP 403`, `KYCStep.TERMINATED`) and purges all temporary vault files.

---

## 3. Regulatory Compliance Matrix (Indian Banking & Capital Markets Standards)

1. **Sovereign Territory Enforcement (RBI V-CIP Section 18)**: Both GPS coordinates and resolved network IP country must originate within India.
2. **Two-Strike Proxy Coaching Defense**: YuNet prominent-face counting plus multimodal inspection catches third-party intruders across liveness, card, and signature captures—issuing a Strike 1 warning on transient accidental walk-bys and immediately terminating the session plus purging temporary media on Strike 2.
3. **Track-Conditional SEBI Specimen Signature**: Skips signature collection cleanly under Banking RBI V-CIP rules while enforcing PAN-matched Specimen Signature verification and vector PDF inclusion for Capital Markets / Demat / CKYC onboarding.
4. **Mandatory Aadhaar PII Masking (UIDAI Circulars)**: The Document Inspection Agent automatically redacts the first 8 digits (`XXXX-XXXX-1234`) in memory before persistence.
5. **Tamper-Evident WORM Audit Trail (PMLA Rule 9A)**: Every completed session generates an official vector PDF dossier (`reportlab`) sealed with a cryptographic SHA-256 signature over the risk score, coordinates, masked IDs, track status, and biometric similarity score.

---

## 4. What It Does vs. How It Does It (Module Walkthrough)

- **Client Layer (`frontend/src/`)**: Captures consent and GPS, issues visual Do/Don't guidelines, runs the 3-frame photometric strobe burst in `CameraOverlay.jsx`, displays strict error rejections on mismatch, and renders the Audit Dashboard (`AuditCertificateView.jsx`) with one-click vector PDF download.
- **Orchestrator Agent (`backend/app/agents/orchestrator.py`)**: Issues randomized active liveness challenges with 30-second TTL and advances the finite state machine.
- **Document Forensics Agent (`backend/app/agents/document_ocr.py`)**: Uses multimodal vision to classify cards, inspect for tampering, extract structured fields, enforce Aadhaar masking, and locate the holder's portrait bounding box.
- **Biometrics Agent (`backend/app/agents/biometrics.py`)**: Enhances both selfie and ID crops via percentile haze removal + CLAHE and calculates 1:1 matching via 5-landmark affine-aligned OpenCV `FaceDetectorYN` (YuNet) + `FaceRecognizerSF` (SFace 128-D ResNet embeddings), with periocular structural fallback.
- **Compliance Auditor Agent (`backend/app/agents/compliance.py`)**: Executes dual IP-GPS anti-VPN verification, Jaro-Winkler / Token-Sort fuzzy name matching, composite risk scoring (0 to 100), and SHA-256 dossier signing.
- **Vector PDF Engine (`backend/app/core/pdf_generator.py`)**: Renders a bank-grade multi-section RBI compliance dossier summarizing identity checks, photometric/FFT telemetry, and cryptographic proof.

---

## 5. Competitive Differentiation Against Commercial Vendors

Commercial Video KYC platforms typically stream uncompressed video to cloud GPU clusters, driving costs to $0.15-$0.45 per session, while remaining vulnerable to static single-frame degradation or mid-session device swaps. This architecture moves frame acquisition and photometric strobe sequencing to the client browser, retains deterministic OpenCV anti-spoofing and CLAHE on standard CPUs, enforces continuous multi-face checks, and bundles the complete regulatory evidence into a single vector PDF dossier at near-zero infrastructure cost.
