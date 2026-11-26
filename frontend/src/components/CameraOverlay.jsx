import React, { useRef, useEffect, useState, useCallback } from 'react';
import {
  Camera,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Eye,
  Info,
  Check,
  X,
  Zap,
  ScanLine,
  VideoOff,
  RotateCcw
} from 'lucide-react';

/**
 * CameraOverlay Component (Industry Two-Phase Liveness + On-Demand Camera Lifecycle)
 * For FACE_OVAL:
 *   - Sub-step 1 ('CHALLENGE'): User performs randomized motion (e.g. Turn Head Left / Blink)
 *     and captures challenge frame without contaminating the reference selfie.
 *   - Sub-step 2 ('FRONTAL'): User returns to 0-degree straight pose; captures 3-frame
 *     photometric strobe burst, turns hardware camera OFF immediately, and scans frozen frontal frame.
 * For ID_CARD:
 *   - Single crisp front-side capture -> turns camera OFF -> scans frozen card frame.
 */
export default function CameraOverlay({
  mode = 'FACE_OVAL',
  promptText = 'Align your face inside the oval',
  challengeAction = null,
  onCapture,
  isProcessing = false,
  hasError = false
}) {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);
  const challengeBlobRef = useRef(null);

  const [cameraState, setCameraState] = useState('IDLE'); // 'IDLE' | 'LIVE' | 'SCANNING' | 'REVIEW_ERROR'
  const [livenessPhase, setLivenessPhase] = useState('CHALLENGE'); // 'CHALLENGE' | 'FRONTAL'
  const [cameraError, setCameraError] = useState(null);
  const [capturedPreviewUrl, setCapturedPreviewUrl] = useState(null);
  const [isCapturingBurst, setIsCapturingBurst] = useState(false);
  const [strobeColor, setStrobeColor] = useState(null);

  const stopHardwareCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(track => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      stopHardwareCamera();
      if (capturedPreviewUrl) {
        URL.revokeObjectURL(capturedPreviewUrl);
      }
    };
  }, [stopHardwareCamera, capturedPreviewUrl]);

  useEffect(() => {
    if (!isProcessing && !isCapturingBurst && cameraState === 'SCANNING' && hasError) {
      setCameraState('REVIEW_ERROR');
    }
  }, [isProcessing, isCapturingBurst, cameraState, hasError]);

  const startHardwareCamera = async () => {
    try {
      setCameraError(null);
      challengeBlobRef.current = null;
      setLivenessPhase('CHALLENGE');

      if (capturedPreviewUrl) {
        URL.revokeObjectURL(capturedPreviewUrl);
        setCapturedPreviewUrl(null);
      }

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setCameraError('Camera API not accessible in this browser. Please use Chrome or Edge on localhost/HTTPS.');
        return;
      }

      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          width: { ideal: 1280 },
          height: { ideal: 720 },
          facingMode: mode === 'FACE_OVAL' ? 'user' : 'environment'
        },
        audio: false
      });
      streamRef.current = stream;
      setCameraState('LIVE');

      setTimeout(() => {
        if (videoRef.current && streamRef.current) {
          videoRef.current.srcObject = streamRef.current;
        }
      }, 40);
    } catch (err) {
      console.error('Camera initialization error:', err);
      setCameraError('Camera access denied or busy. Please allow camera permissions to proceed with Video KYC.');
    }
  };

  const grabCanvasBlob = () => {
    return new Promise((resolve) => {
      if (!videoRef.current || !canvasRef.current) {
        resolve(null);
        return;
      }
      const video = videoRef.current;
      const canvas = canvasRef.current;
      const width = video.videoWidth || 1280;
      const height = video.videoHeight || 720;
      canvas.width = width;
      canvas.height = height;

      const ctx = canvas.getContext('2d');
      ctx.drawImage(video, 0, 0, width, height);
      canvas.toBlob((blob) => resolve(blob), 'image/jpeg', 0.95);
    });
  };

  const sleep = (ms) => new Promise((res) => setTimeout(res, ms));

  const handleCaptureAndScan = async () => {
    if (!videoRef.current || !canvasRef.current || isCapturingBurst || isProcessing) return;

    if (mode === 'ID_CARD') {
      const blob = await grabCanvasBlob();
      if (blob) {
        const preview = URL.createObjectURL(blob);
        setCapturedPreviewUrl(preview);
        stopHardwareCamera();
        setCameraState('SCANNING');
        if (onCapture) onCapture(blob);
      }
      return;
    }

    // FACE_OVAL Sub-Step 1: Capture Active Challenge Motion Frame -> Advance immediately to Frontal Step
    if (livenessPhase === 'CHALLENGE') {
      const chalBlob = await grabCanvasBlob();
      if (chalBlob) {
        challengeBlobRef.current = chalBlob;
        setLivenessPhase('FRONTAL');
      }
      return;
    }

    // FACE_OVAL Sub-Step 2: Look Straight Ahead -> 3-Frame Photometric Burst -> Turn OFF Camera -> Scan
    setIsCapturingBurst(true);
    try {
      const burstBlobs = [];

      const f1 = await grabCanvasBlob();
      if (f1) burstBlobs.push(f1);

      setStrobeColor('CYAN');
      await sleep(150);
      const f2 = await grabCanvasBlob();
      if (f2) burstBlobs.push(f2);

      setStrobeColor('AMBER');
      await sleep(150);
      const f3 = await grabCanvasBlob();
      if (f3) burstBlobs.push(f3);

      setStrobeColor(null);

      if (burstBlobs.length > 0) {
        const preview = URL.createObjectURL(burstBlobs[0]);
        setCapturedPreviewUrl(preview);
        stopHardwareCamera();
        setCameraState('SCANNING');
        if (onCapture) onCapture(burstBlobs, challengeBlobRef.current);
      }
    } finally {
      setStrobeColor(null);
      setIsCapturingBurst(false);
    }
  };

  const guidelines = mode === 'FACE_OVAL' ? {
    title: "Two-Phase Live Liveness & No-Spectacles Guidelines",
    dos: [
      "Step 1: Perform the randomized prompt (e.g. turn head slightly) and capture",
      "Step 2: Look STRAIGHT ahead (0 deg) without specs/glasses for your reference selfie",
      "Keep still during the brief Cyan & Amber verification strobe"
    ],
    donts: [
      "Do NOT capture your Step 2 reference portrait while turned sideways",
      "Do NOT wear specs, reading glasses, sunglasses, caps, or masks",
      "Do NOT allow any other person into the camera frame"
    ]
  } : {
    title: "Physical Identity Card Guidelines (FRONT SIDE ONLY)",
    dos: [
      "Show the FRONT SIDE displaying your photo, legal name, and ID number",
      "Hold physical card close enough so text and portrait fill the green border",
      "Hold steady for 1 second before clicking Capture & Scan"
    ],
    donts: [
      "Do NOT show the BACK side (address or helpline side) without your photo",
      "Avoid ceiling tube-light glare or fingers covering your card portrait",
      "Digital photos on phone screens or photocopies will be rejected"
    ]
  };

  const busy = isProcessing || isCapturingBurst;
  const isFrontalPhase = mode === 'FACE_OVAL' && livenessPhase === 'FRONTAL';

  return (
    <div className="w-full max-w-4xl mx-auto space-y-6">
      {strobeColor && (
        <div
          className={`fixed inset-0 z-50 pointer-events-none transition-colors duration-75 ${
            strobeColor === 'CYAN' ? 'bg-cyan-400/75' : 'bg-orange-500/75'
          }`}
        />
      )}

      <div className="relative w-full rounded-3xl overflow-hidden bg-slate-900 border border-slate-800 shadow-2xl">
        <canvas ref={canvasRef} className="hidden" />

        <div className="relative aspect-video w-full bg-slate-950 flex items-center justify-center overflow-hidden">
          {cameraState === 'IDLE' && (
            <div className="p-8 text-center max-w-md flex flex-col items-center space-y-4">
              <div className="p-4 bg-slate-900 border border-slate-800 rounded-2xl text-sky-400">
                <VideoOff className="w-10 h-10" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">Camera is Currently Off (Privacy Standby)</h3>
                <p className="text-xs text-slate-400 mt-1">
                  {mode === 'FACE_OVAL'
                    ? 'Remove eyeglasses/specs first. You will perform a quick liveness prompt, then capture a straight-ahead (0 deg) portrait.'
                    : 'Keep the FRONT SIDE of your physical ID card ready in hand, then open the camera to scan.'}
                </p>
              </div>
              {cameraError && (
                <p className="text-xs text-rose-400 bg-rose-500/10 border border-rose-500/20 px-3 py-2 rounded-xl">
                  {cameraError}
                </p>
              )}
              <button
                type="button"
                onClick={startHardwareCamera}
                className="flex items-center gap-2 px-7 py-3 bg-sky-500 hover:bg-sky-400 active:scale-95 text-white rounded-xl text-xs font-bold shadow-lg shadow-sky-500/25 transition"
              >
                <Camera className="w-4 h-4" />
                <span>Open Camera for {mode === 'FACE_OVAL' ? 'Live Face' : 'Card Scan'}</span>
              </button>
            </div>
          )}

          {cameraState === 'LIVE' && (
            <>
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                className={`w-full h-full object-cover ${mode === 'FACE_OVAL' ? '-scale-x-100' : ''}`}
              />

              <div className="absolute inset-0 pointer-events-none flex items-center justify-center">
                {mode === 'FACE_OVAL' ? (
                  <div className={`relative w-56 h-72 border-2 border-dashed rounded-[50%] shadow-[0_0_0_9999px_rgba(2,6,23,0.7)] flex items-center justify-center transition-colors ${
                    isFrontalPhase ? 'border-emerald-400' : 'border-sky-400'
                  }`}>
                    <div className={`absolute top-3 px-3 py-1 backdrop-blur text-white text-[11px] font-bold rounded-full uppercase tracking-wider ${
                      isFrontalPhase ? 'bg-emerald-500/90' : 'bg-sky-500/90'
                    }`}>
                      {isFrontalPhase ? 'Look Straight (0°)' : 'Perform Challenge'}
                    </div>
                  </div>
                ) : (
                  <div className="relative w-[420px] max-w-[90%] h-64 border-2 border-emerald-400 rounded-2xl shadow-[0_0_0_9999px_rgba(2,6,23,0.7)] flex items-center justify-center">
                    <div className="absolute top-0 left-0 w-6 h-6 border-t-4 border-l-4 border-emerald-400 rounded-tl -mt-1 -ml-1" />
                    <div className="absolute top-0 right-0 w-6 h-6 border-t-4 border-r-4 border-emerald-400 rounded-tr -mt-1 -mr-1" />
                    <div className="absolute bottom-0 left-0 w-6 h-6 border-b-4 border-l-4 border-emerald-400 rounded-bl -mb-1 -ml-1" />
                    <div className="absolute bottom-0 right-0 w-6 h-6 border-b-4 border-r-4 border-emerald-400 rounded-br -mb-1 -mr-1" />
                    <div className="absolute top-3 px-3 py-1 bg-emerald-500/90 backdrop-blur text-white text-[11px] font-bold rounded-full uppercase tracking-wider">
                      Fill Box With Card Front
                    </div>
                  </div>
                )}
              </div>

              {(challengeAction || isFrontalPhase) && (
                <div className={`absolute top-4 left-4 right-4 bg-slate-900/95 border backdrop-blur-md p-3 rounded-2xl flex items-center justify-between gap-3 ${
                  isFrontalPhase ? 'border-emerald-500/50' : 'border-sky-500/40'
                }`}>
                  <div className="flex items-center gap-3">
                    <Eye className={`w-5 h-5 flex-shrink-0 ${isFrontalPhase ? 'text-emerald-400' : 'text-sky-400'}`} />
                    <div>
                      <p className={`text-[10px] font-bold uppercase tracking-wider ${isFrontalPhase ? 'text-emerald-400' : 'text-sky-400'}`}>
                        {mode === 'FACE_OVAL'
                          ? isFrontalPhase
                            ? 'Step 2 of 2: Straight Biometric Reference Portrait'
                            : 'Step 1 of 2: Active Anti-Replay Challenge'
                          : 'Document Alignment'}
                      </p>
                      <p className="text-xs font-semibold text-white">
                        {isFrontalPhase
                          ? 'Now look STRAIGHT ahead into the camera lens (0°) for your matching selfie.'
                          : challengeAction}
                      </p>
                    </div>
                  </div>
                  {mode === 'FACE_OVAL' && (
                    <span className="hidden sm:inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-cyan-500/10 border border-cyan-500/30 text-[10px] font-semibold text-cyan-300">
                      <Zap className="w-3 h-3" />
                      {isFrontalPhase ? 'Photometric Strobe Ready' : 'Challenge Phase'}
                    </span>
                  )}
                </div>
              )}
            </>
          )}

          {(cameraState === 'SCANNING' || cameraState === 'REVIEW_ERROR') && capturedPreviewUrl && (
            <div className="relative w-full h-full bg-slate-950 flex items-center justify-center">
              <img
                src={capturedPreviewUrl}
                alt="Captured verification snapshot"
                className={`w-full h-full object-contain ${mode === 'FACE_OVAL' ? '-scale-x-100' : ''}`}
              />

              {cameraState === 'SCANNING' && (
                <>
                  <div className="absolute inset-0 bg-slate-950/35 pointer-events-none" />
                  <div className="absolute left-0 right-0 h-1 bg-cyan-400 shadow-[0_0_20px_4px_rgba(34,211,238,0.85)] animate-scan-sweep pointer-events-none" />
                  <div className="absolute bottom-5 px-4 py-2 bg-slate-900/90 border border-cyan-500/40 backdrop-blur-md rounded-full flex items-center gap-2.5 text-cyan-300 text-xs font-bold shadow-xl">
                    <ScanLine className="w-4 h-4 animate-pulse" />
                    <span>Camera Off — AI Agents Scanning Captured Photo...</span>
                  </div>
                </>
              )}

              {cameraState === 'REVIEW_ERROR' && (
                <div className="absolute inset-0 bg-rose-950/45 flex items-center justify-center pointer-events-none">
                  <div className="px-4 py-2 bg-rose-900/90 border border-rose-500/50 rounded-full text-xs font-bold text-rose-100">
                    Verification Failed — See Alert Above & Retake
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="p-4 bg-slate-950 flex flex-col sm:flex-row items-center justify-between gap-4 border-t border-slate-800">
          <div>
            <p className="text-sm font-semibold text-slate-100">
              {isFrontalPhase
                ? 'Look straight ahead (0°) inside the green oval.'
                : promptText}
            </p>
            <p className="text-xs text-slate-400">
              {cameraState === 'IDLE' && 'Camera remains off until you activate it.'}
              {cameraState === 'LIVE' && mode === 'FACE_OVAL' && livenessPhase === 'CHALLENGE' && 'Perform the challenge prompt first, then click 1. Capture Challenge.'}
              {cameraState === 'LIVE' && isFrontalPhase && 'Camera will automatically turn off after the frontal strobe burst.'}
              {cameraState === 'LIVE' && mode === 'ID_CARD' && 'Camera will automatically turn off as soon as you capture.'}
              {cameraState === 'SCANNING' && 'Hardware camera turned off. Inspecting captured image...'}
              {cameraState === 'REVIEW_ERROR' && 'Review issue above and click Retake Photo to re-open camera.'}
            </p>
          </div>

          <div className="flex items-center gap-3 w-full sm:w-auto">
            {cameraState === 'LIVE' && (
              <>
                <button
                  type="button"
                  onClick={() => {
                    stopHardwareCamera();
                    setCameraState('IDLE');
                  }}
                  disabled={busy}
                  className="px-4 py-2.5 rounded-xl font-semibold text-xs bg-slate-800 hover:bg-slate-700 text-slate-300 transition"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleCaptureAndScan}
                  disabled={busy}
                  className={`flex-1 sm:flex-none flex items-center justify-center gap-2 px-7 py-3 rounded-xl font-semibold text-xs text-white active:scale-95 shadow-lg transition ${
                    isFrontalPhase
                      ? 'bg-emerald-500 hover:bg-emerald-400 shadow-emerald-500/20'
                      : 'bg-sky-500 hover:bg-sky-400 shadow-sky-500/20'
                  }`}
                >
                  {isCapturingBurst ? (
                    <>
                      <Zap className="w-4 h-4 animate-pulse text-cyan-300" />
                      <span>Capturing Frontal Burst...</span>
                    </>
                  ) : mode === 'FACE_OVAL' && livenessPhase === 'CHALLENGE' ? (
                    <>
                      <Camera className="w-4 h-4" />
                      <span>1. Capture Challenge Motion</span>
                    </>
                  ) : mode === 'FACE_OVAL' && isFrontalPhase ? (
                    <>
                      <Camera className="w-4 h-4" />
                      <span>2. Capture Frontal Portrait & Scan</span>
                    </>
                  ) : (
                    <>
                      <Camera className="w-4 h-4" />
                      <span>Capture & Scan</span>
                    </>
                  )}
                </button>
              </>
            )}

            {cameraState === 'SCANNING' && (
              <div className="flex items-center gap-2 px-6 py-2.5 rounded-xl bg-slate-800 text-cyan-300 text-xs font-semibold">
                <RefreshCw className="w-4 h-4 animate-spin" />
                <span>Scanning Photo...</span>
              </div>
            )}

            {cameraState === 'REVIEW_ERROR' && (
              <button
                type="button"
                onClick={startHardwareCamera}
                className="w-full sm:w-auto flex items-center justify-center gap-2 px-7 py-3 rounded-xl font-semibold text-xs text-white bg-amber-500 hover:bg-amber-400 active:scale-95 shadow-lg shadow-amber-500/20 transition"
              >
                <RotateCcw className="w-4 h-4" />
                <span>Retake Photo</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Reference Guidelines Card */}
      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5 sm:p-6 shadow-xl space-y-4">
        <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
          <div className="flex items-center gap-2 text-slate-200 font-semibold text-xs uppercase tracking-wider">
            <Info className="w-4 h-4 text-sky-400" />
            <span>{guidelines.title}</span>
          </div>
          <span className="text-[11px] text-slate-400">Reserve Bank of India Standard</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="bg-slate-950/60 p-4 rounded-2xl border border-emerald-500/20 space-y-2.5">
            <p className="text-xs font-bold text-emerald-400 uppercase tracking-wider flex items-center gap-1.5">
              <Check className="w-4 h-4" />
              Required (Do)
            </p>
            <ul className="space-y-2">
              {guidelines.dos.map((item, idx) => (
                <li key={idx} className="flex items-start gap-2 text-xs text-slate-300">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 mt-0.5 flex-shrink-0" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="bg-slate-950/60 p-4 rounded-2xl border border-rose-500/20 space-y-2.5">
            <p className="text-xs font-bold text-rose-400 uppercase tracking-wider flex items-center gap-1.5">
              <X className="w-4 h-4" />
              Prohibited (Don't)
            </p>
            <ul className="space-y-2">
              {guidelines.donts.map((item, idx) => (
                <li key={idx} className="flex items-start gap-2 text-xs text-slate-300">
                  <AlertTriangle className="w-3.5 h-3.5 text-rose-400 mt-0.5 flex-shrink-0" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
