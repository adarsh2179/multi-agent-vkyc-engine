# Enterprise Multi-Agent Video KYC and Biometric Verification Platform

A regulatory-compliant, cloud-native Video-based Customer Identification Process (V-CIP) and Digital e-KYC platform engineered in accordance with Reserve Bank of India (RBI Master Direction on KYC, Section 18), SEBI / CKYC / KRA Capital Markets mandates, Prevention of Money Laundering Rules (Rule 9A), and UIDAI Aadhaar privacy standards.

The system orchestrates specialized autonomous agents to conduct unattended live customer verifications featuring dual regulatory track selection (Banking RBI V-CIP vs SEBI Capital Markets with mandatory specimen signature), two-strike third-party proxy termination, photometric burst anti-spoofing, 2D FFT screen replay detection, dual server-side IP and GPS validation, multimodal identity document forensics, CLAHE-enhanced 128-D neural biometric matching, and vector PDF audit dossier generation.

---

## System Architecture

The platform implements an edge-cloud hybrid design that keeps real-time framing, quality gating, and photometric illumination in the browser while running forensic verification, biometric matching, and compliance auditing asynchronously on the backend.

```
                                [ Client Browser ]
           (React 18 + W3C Live MediaDevices + Photometric Strobe Burst)
                                         |
                           REST API / FormData (FastAPI)
                                         |
                                         v
+-------------------------------------------------------------------------------+
|                      HOST ORCHESTRATOR AGENT (FSM)                            |
|        Enforces Linear Step Prerequisites, Session TTL, and Challenges        |
+-------------+--------------------------+--------------------------+-----------+
              |                          |                          |
   Step 2: Consent & Geo       Step 3: Biometric Burst     Step 4 & 5: ID Cards
              |                          |                          |
              v                          v                          v
+---------------------------+  +--------------------+  +------------------------+
| DUAL IP-GPS VERIFICATION  |  |  VISION & PAD CORE |  |  DOCUMENT & OCR AGENT  |
| - India Bounding Box Check|  | - 3-Frame IQA Pick |  | - PAN vs Aadhaar Gate  |
| - Server Geo-IP CrossCheck|  | - Frozen MSE Block |  | - UIDAI 8-Digit Mask   |
| - VPN / Proxy Detection   |  | - Photometric Shift|  | - OpenCV QR Detection  |
+---------------------------+  | - 2D FFT Moire Test|  | - Portrait Crop Boxes  |
                               | - Multi-Face Abort |  +-----------+------------+
                               +---------+----------+              |
                                         |                         |
                                 Best IQA Selfie           ID Photo Crop
                                         |                         |
                                         +------------+------------+
                                                      |
                                                      v
                                      +-------------------------------+
                                      |   BIOMETRICS MATCH ENGINE     |
                                      | - LAB-Space CLAHE Enhancement |
                                      | - YuNet 5-Pt + SFace 128-D    |
                                      +---------------+---------------+
                                                      |
                                                      v
                                      +-------------------------------+
                                      |   COMPLIANCE AUDITOR AGENT    |
                                      | - Jaro-Winkler Fuzzy Match    |
                                      | - 0-100 Composite Risk Score  |
                                      | - SHA-256 Vector PDF Dossier  |
                                      +-------------------------------+
```

---

## Key Security and Regulatory Controls

### 1. Live Capture Only, On-Demand Camera Lifecycle, and Adaptive Framing
Under RBI V-CIP guidelines, uploading pre-saved gallery files is prohibited. The interface keeps the hardware camera off in standby until explicitly activated, turns off the webcam stream the moment a frame is captured, and renders a laser scan animation over the frozen image during AI verification. Adaptive overlays guide users with a vertical 3:4 oval mask for facial liveness and an ISO/IEC 7810 ID-1 frame for PAN and Aadhaar presentation.

### 2. Decoupled Two-Phase Liveness (Active Motion + 0-Degree Frontal Portrait)
In banking biometrics, comparing a 30-degree turned head against a frontal PAN/Aadhaar portrait causes severe foreshortening distortion. The system decouples the two tasks inside the same camera session:
- **Phase 1 (Active Liveness Motion)**: User executes the randomized challenge (e.g., head turn or blink) and captures a challenge verification frame.
- **Phase 2 (0-Degree Frontal Reference Portrait + Strobe Burst)**: User returns straight ahead (`0 deg`), triggering a 3-frame photometric strobe burst (Baseline, Cyan, Amber).
- Backend enforces YuNet 5-landmark **Frontal Head-Pose Symmetry** (`yaw_asymmetry <= 0.55`, rejecting sideways reference shots), checks challenge motion disparity (`MSE`), detects eyeglasses/specs/masks/multiple people, blocks identical virtual-camera clones, and retains only the un-tinted `0 deg` Baseline frame as `reference_selfie.jpg`.

### 3. 90-Second Inactivity Timer and Atomic Session Rollback
Each active verification step enforces a strict 90-second inactivity countdown on both the client UI and FastAPI server. On timeout (`HTTP 408`) or user cancellation, `/rollback` purges all temporary biometric selfies and document images from the storage vault.

### 4. Dual Server-Side Geo-IP and Client GPS Triangulation
Browser GPS coordinates are cross-verified on the backend against India's sovereign borders (Latitudes 8.0 to 37.5 N; Longitudes 68.0 to 97.5 E) alongside server-side IP geolocation (`ip-api.com`). Connections originating outside India or routed through VPN/data-center proxies are rejected or penalized in risk scoring.

### 5. Two-Strike Third-Party Proxy Escalation
Across every live biometric, identity card, and paper-signature frame, the platform runs YuNet prominent-face counting (`count_prominent_live_faces`) alongside multimodal detection (`multiple_people_detected`, `extra_live_person_in_frame`) to catch coaching or third-party presence while ignoring small printed card portraits:
- **Strike 1 (Warning - HTTP 400)**: The contaminated frame is rejected with an explicit warning alerting the user to ensure no other person enters the frame.
- **Strike 2 (Immediate Session Termination - HTTP 403)**: A repeat proxy detection within the same session immediately terminates verification, marks the FSM state as `TERMINATED`, and purges all temporary artifacts from the storage vault.

### 6. Dual Regulatory Track Architecture (RBI V-CIP vs SEBI / CKYC / KRA)
Before initiating verification, applicants select the governing regulatory track on Step 0:
- **Banking & Fintech Video KYC (`BANKING_RBI_VCIP` — RBI Master Direction Section 18)**: Used by scheduled banks, NBFCs, and fintech lenders. Live Video Selfie + PAN Card + Aadhaar Card satisfy KYC requirements; the Specimen Signature step is automatically skipped.
- **Capital Markets & Wealth e-KYC (`CAPITAL_MARKETS_SEBI` — SEBI / CKYC / KRA)**: Used by brokerages, mutual fund platforms, Demat providers, and investment banks. Dynamically inserts a mandatory **Specimen Signature (`SignatureStep.jsx`)** stage supporting both an HTML5 stylus/mouse Signature Pad (`CANVAS_PAD`) and on-demand white-paper live camera capture (`LIVE_PAPER_CAMERA`), audited against the signature printed on the applicant's PAN Card.

### 7. Strict Document Mismatch, Front/Back Orientation Gate, QR Scan, and PII Masking
The multimodal Document Inspection Agent (`gemini-3.5-flash-lite`) classifies physical identity cards, enforces orientation (`FRONT` vs `BACK`), and verifies portrait extraction directly at upload time:
- Wrong-card submissions (such as holding Aadhaar during the PAN step) are rejected immediately (`HTTP 400`).
- Back-side submissions (address or helpline sides lacking a holder photograph) are blocked immediately on the capture step (`Back Side of Card Detected`) so the applicant can flip to the front side instead of failing later at audit time.
- OpenCV runs a backup YuNet portrait scan alongside multi-scale Aadhaar QR detection, PAN regex syntax checks, and automatic 8-digit Aadhaar PII redaction (`XXXX-XXXX-1234`).

### 8. 5-Landmark Aligned 128-D Biometrics, Drift Adjudication, and Maker-Checker Routing
Faded or aged 150-DPI card portraits are restored via percentile contrast stretching, LAB-space CLAHE, and unsharp masking prior to matching. OpenCV `FaceDetectorYN` (YuNet) locates 5 facial landmarks (eyes, nose, mouth corners) and `FaceRecognizerSF` (SFace) performs affine alignment into a 112x112 periocular/mid-face core—stripping scalp/hair, baldness, beards, and room backgrounds before computing 128-D ResNet cosine similarity. For borderline variance (`35%–74.9%`) on aged or faded cards, Gemini Vision conducts a craniofacial forensic comparison and routes valid cardholders to `MANUAL_REVIEW` (RBI Section 18 Authorized Officer Maker-Checker escalation) rather than falsely marking them as rejected fraud. Final outcomes are compiled into an official vector PDF dossier (`reportlab`) sealed with a cryptographic SHA-256 hash.

---

## Technology Stack

- Backend API: Python 3.11, FastAPI, Uvicorn, Pydantic v2
- Multimodal Vision AI: Google Gemini (`gemini-3.5-flash-lite`)
- Computer Vision and Biometrics: OpenCV 4.10 Headless (`FaceDetectorYN` YuNet + `FaceRecognizerSF` SFace 128-D ONNX), NumPy, CLAHE, 2D FFT Moire
- Identity Matching and PDF: RapidFuzz (Jaro-Winkler / Token-Sort), ReportLab
- Frontend Client: React 18, Vite, Tailwind CSS, Lucide Icons, W3C MediaDevices
- Cloud Infrastructure: AWS Boto3 (S3 AES-256 Vault, DynamoDB with Decimal serialization and TTL), AWS CloudFormation, Docker

---

## Project Directory Structure

```text
video_kyc_project/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI routing, mismatch gates, burst endpoints
│   │   ├── config.py                # Pydantic v2 settings with LRU cache singleton
│   │   ├── schemas/
│   │   │   └── kyc.py               # Finite State Machine, telemetry, and dossier schemas
│   │   ├── core/
│   │   │   ├── vision_utils.py      # IQA burst, MSE anti-clone, FFT moire, CLAHE, QR scan
│   │   │   ├── pdf_generator.py     # Vector PDF regulatory dossier generator
│   │   │   └── cloud_storage.py     # Dual-mode AWS S3/DynamoDB + Local Mock Vault
│   │   └── agents/
│   │       ├── orchestrator.py      # Host Agent managing state and active challenges
│   │       ├── biometrics.py        # YuNet 5-landmark + SFace 128-D + CLAHE matcher
│   │       ├── document_ocr.py      # Gemini Vision Agent with strict classification
│   │       └── compliance.py        # Dual IP-GPS, Verhoeff/PAN checks, SHA-256 seal
│   ├── test_pipeline.py             # End-to-end automated invariant verification suite
│   ├── Dockerfile                   # Production container definition
│   ├── requirements.txt             # Version-pinned Python dependencies
│   └── .env.example                 # Environment variable template
├── frontend/
│   ├── src/
│   │   ├── App.jsx                  # KYC session state workflow controller
│   │   ├── index.css                # Tailwind base styling
│   │   ├── components/
│   │   │   ├── CameraOverlay.jsx    # Live oval/ID framing and photometric strobe burst
│   │   │   ├── SignatureStep.jsx    # SEBI specimen signature pad and paper-cam capture
│   │   │   └── AuditCertificateView.jsx # Risk dashboard and PDF download trigger
│   │   └── services/
│   │       └── api.js               # Typed multipart and JSON API client
│   ├── package.json                 # React 18, Vite, Tailwind dependencies
│   ├── vite.config.js               # Vite dev/build configuration
│   └── tailwind.config.js           # Custom theme configuration
├── docs/
│   ├── sample_audit_dossier.pdf     # Sanitized synthetic SHA-256 vector PDF sample
│   └── sample_audit_dossier_preview.png
├── infra/
│   └── cloudformation.yaml          # Zero-cost AWS S3 + DynamoDB infrastructure template
├── docker-compose.yml               # Container orchestration
├── PROJECT_SUMMARY.md               # Complete end-to-end engineering summary
└── README.md                        # Repository documentation
```

---

## Sample Regulatory Audit Output (Sanitized Synthetic Dossier)

For applicant privacy, zero real identity numbers or GPS logs are included in this repository. Below is an actual vector PDF audit dossier rendered by `pdf_generator.py` using synthetic demonstration inputs (`AUTO_APPROVED`, `0.0/100` composite risk, `78.4%` SFace biometric match, masked Aadhaar `XXXX-XXXX-4321`, and immutable SHA-256 WORM seal):

![Sample Regulatory Audit Dossier](docs/sample_audit_dossier_preview.png)

Download full vector PDF: [docs/sample_audit_dossier.pdf](docs/sample_audit_dossier.pdf)

---

## Local Setup and Verification

### 1. Start the Backend Server
```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```
- Swagger API Documentation: `http://localhost:8000/docs`
- Health Probe: `http://localhost:8000/health`

### 2. Start the Frontend Application
```bash
cd frontend
npm install
npm run dev
```
- Web Interface: `http://localhost:5173/`

### 3. Run the Automated End-to-End Test Suite
```bash
python backend/test_pipeline.py
```

---

## Zero-Cost AWS Deployment Architecture

1. Deploy storage and state resources using `infra/cloudformation.yaml` (creates an AES-256 encrypted S3 Vault, S3 Static Web Bucket, and DynamoDB Session Table with 24-hour TTL within AWS Free Tier limits).
2. Deploy the containerized FastAPI backend (`backend/Dockerfile`) on an Amazon EC2 `t2.micro` instance (750 hours/month free for 12 months) with `USE_MOCK_AWS=false`.
3. Build the static React bundle (`npm run build`), sync `frontend/dist` to the S3 Web Bucket, and attach an Amazon CloudFront distribution (1 TB/month Always Free).
