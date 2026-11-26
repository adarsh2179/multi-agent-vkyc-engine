import React, { useRef, useState, useEffect } from 'react';
import { PenTool, Camera, RotateCcw, CheckCircle2, ScanLine, ShieldAlert, VideoOff } from 'lucide-react';

/**
 * SignatureStep
 * Dual-mode Specimen Signature capture for Capital Markets & Wealth e-KYC (SEBI / CKYC / KRA):
 *   1) Interactive HTML5 Canvas Signature Pad (mouse / touch / stylus)
 *   2) On-Demand Live Camera capture of ink signature on plain white paper
 */
export default function SignatureStep({ onCapture, isProcessing, hasError }) {
  const [captureMode, setCaptureMode] = useState('CANVAS_PAD'); // 'CANVAS_PAD' | 'LIVE_PAPER_CAMERA'
  const [hasStroke, setHasStroke] = useState(false);

  // Canvas Pad refs/state
  const padCanvasRef = useRef(null);
  const isDrawingRef = useRef(false);
  const lastPointRef = useRef(null);
  const [padPreviewUrl, setPadPreviewUrl] = useState(null);

  // Live Paper Camera refs/state (mirrors CameraOverlay lifecycle)
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [cameraState, setCameraState] = useState('IDLE'); // 'IDLE' | 'STREAMING' | 'REVIEWING'
  const [snapshotUrl, setSnapshotUrl] = useState(null);
  const [camError, setCamError] = useState(null);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  };

  const clearPad = () => {
    const canvas = padCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    setHasStroke(false);
    setPadPreviewUrl(null);
  };

  useEffect(() => {
    clearPad();
    return () => stopCamera();
  }, []);

  // Re-arm canvas pad if previous submission returned an error
  useEffect(() => {
    if (hasError && !isProcessing && captureMode === 'CANVAS_PAD') {
      setPadPreviewUrl(null);
    }
  }, [hasError, isProcessing, captureMode]);

  const handleModeSwitch = (nextMode) => {
    if (isProcessing) return;
    stopCamera();
    setCameraState('IDLE');
    setSnapshotUrl(null);
    setCamError(null);
    setCaptureMode(nextMode);
  };

  // --- Digital Canvas Signature Pad Handlers ---
  const getCanvasPoint = (e) => {
    const canvas = padCanvasRef.current;
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    return {
      x: (e.clientX - rect.left) * scaleX,
      y: (e.clientY - rect.top) * scaleY,
    };
  };

  const handlePointerDown = (e) => {
    if (isProcessing || captureMode !== 'CANVAS_PAD') return;
    e.currentTarget.setPointerCapture(e.pointerId);
    const pt = getCanvasPoint(e);
    isDrawingRef.current = true;
    lastPointRef.current = pt;

    const ctx = padCanvasRef.current.getContext('2d');
    ctx.fillStyle = '#0f172a';
    ctx.beginPath();
    ctx.arc(pt.x, pt.y, 1.5, 0, Math.PI * 2);
    ctx.fill();
    setHasStroke(true);
  };

  const handlePointerMove = (e) => {
    if (!isDrawingRef.current || isProcessing) return;
    const canvas = padCanvasRef.current;
    const ctx = canvas.getContext('2d');
    const pt = getCanvasPoint(e);
    const prev = lastPointRef.current || pt;

    ctx.strokeStyle = '#0f172a';
    ctx.lineWidth = 3.2;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.beginPath();
    ctx.moveTo(prev.x, prev.y);
    ctx.lineTo(pt.x, pt.y);
    ctx.stroke();

    lastPointRef.current = pt;
  };

  const handlePointerUp = () => {
    isDrawingRef.current = false;
    lastPointRef.current = null;
  };

  const submitCanvasSignature = () => {
    const canvas = padCanvasRef.current;
    if (!canvas || !hasStroke || isProcessing) return;
    setPadPreviewUrl(canvas.toDataURL('image/jpeg', 0.95));
    canvas.toBlob(
      (blob) => {
        if (blob) {
          onCapture(blob, 'CANVAS_PAD');
        }
      },
      'image/jpeg',
      0.95
    );
  };

  // --- Live White Paper Camera Handlers ---
  const openCamera = async () => {
    setCamError(null);
    setSnapshotUrl(null);
    try {
      const mediaStream = await navigator.mediaDevices.getUserMedia({
        video: {
          width: { ideal: 1280 },
          height: { ideal: 720 },
          facingMode: 'user',
        },
        audio: false,
      });
      streamRef.current = mediaStream;
      setCameraState('STREAMING');
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = mediaStream;
          videoRef.current.play().catch(() => {});
        }
      }, 60);
    } catch (err) {
      setCamError('Camera permission denied or webcam unavailable. Use the Signature Pad tab or allow camera access.');
    }
  };

  const capturePaperSignature = () => {
    if (!videoRef.current || isProcessing) return;
    const video = videoRef.current;
    const tempCanvas = document.createElement('canvas');
    tempCanvas.width = video.videoWidth || 1280;
    tempCanvas.height = video.videoHeight || 720;
    const ctx = tempCanvas.getContext('2d');
    ctx.drawImage(video, 0, 0, tempCanvas.width, tempCanvas.height);

    const preview = tempCanvas.toDataURL('image/jpeg', 0.94);
    stopCamera();
    setSnapshotUrl(preview);
    setCameraState('REVIEWING');

    tempCanvas.toBlob(
      (blob) => {
        if (blob) {
          onCapture(blob, 'LIVE_PAPER_CAMERA');
        }
      },
      'image/jpeg',
      0.94
    );
  };

  const handleRetakePaper = () => {
    setSnapshotUrl(null);
    openCamera();
  };

  return (
    <div className="flex flex-col items-center w-full max-w-2xl mx-auto space-y-4">
      {/* Regulatory Header Card */}
      <div className="w-full bg-slate-900 border border-slate-800 rounded-2xl p-4 shadow-xl space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wider bg-violet-500/15 text-violet-300 border border-violet-500/30">
              SEBI / CKYC / KRA Mandatory Requirement
            </span>
            <h3 className="text-base font-bold text-white mt-1.5">
              Specimen Signature Verification (Matched Against PAN)
            </h3>
          </div>
          <div className="flex bg-slate-950 p-1 rounded-xl border border-slate-800 self-start">
            <button
              type="button"
              disabled={isProcessing}
              onClick={() => handleModeSwitch('CANVAS_PAD')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                captureMode === 'CANVAS_PAD'
                  ? 'bg-sky-500 text-white shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <PenTool className="w-3.5 h-3.5" />
              Signature Pad
            </button>
            <button
              type="button"
              disabled={isProcessing}
              onClick={() => handleModeSwitch('LIVE_PAPER_CAMERA')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                captureMode === 'LIVE_PAPER_CAMERA'
                  ? 'bg-sky-500 text-white shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Camera className="w-3.5 h-3.5" />
              White Paper Cam
            </button>
          </div>
        </div>

        <p className="text-xs text-slate-400">
          For Demat, Mutual Fund, and Brokerage onboarding, SEBI requires a verified wet/digital specimen signature matching your PAN Card signature.
        </p>
      </div>

      {/* Mode 1: Interactive Canvas Pad */}
      {captureMode === 'CANVAS_PAD' && (
        <div className="w-full bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-2xl space-y-4">
          <div className="relative rounded-xl overflow-hidden border-2 border-slate-700 bg-white">
            <canvas
              ref={padCanvasRef}
              width={720}
              height={260}
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerLeave={handlePointerUp}
              className="w-full h-52 sm:h-60 cursor-crosshair touch-none block"
            />
            {!hasStroke && !isProcessing && (
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-slate-400">
                <p className="text-sm font-medium">Sign cleanly inside this white box</p>
                <p className="text-[11px] mt-0.5 text-slate-400">Signature should match your PAN Card signature</p>
              </div>
            )}
            <div className="pointer-events-none absolute inset-x-8 bottom-7 border-b border-dashed border-slate-300" />

            {/* Freeze + Laser Scan Overlay while submitting */}
            {isProcessing && (
              <div className="absolute inset-0 bg-slate-950/35 flex flex-col items-center justify-center">
                {padPreviewUrl && (
                  <img src={padPreviewUrl} alt="Captured Signature" className="absolute inset-0 w-full h-full object-contain bg-white opacity-95" />
                )}
                <div className="relative z-10 w-full h-full">
                  <div className="absolute inset-x-0 h-1 bg-sky-400 shadow-[0_0_20px_4px_rgba(56,189,248,0.85)] animate-scan-sweep" />
                  <div className="absolute inset-0 flex items-center justify-center">
                    <div className="bg-slate-950/85 border border-sky-500/40 px-4 py-2 rounded-full flex items-center gap-2 text-xs font-semibold text-sky-300 shadow-lg">
                      <ScanLine className="w-4 h-4 animate-pulse" />
                      Validating Specimen Signature vs PAN...
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={clearPad}
              disabled={isProcessing || !hasStroke}
              className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-200 transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Clear Signature
            </button>
            <button
              type="button"
              onClick={submitCanvasSignature}
              disabled={isProcessing || !hasStroke}
              className="flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-semibold bg-sky-500 hover:bg-sky-400 disabled:bg-slate-700 disabled:text-slate-400 text-white shadow-lg shadow-sky-500/20 transition"
            >
              <CheckCircle2 className="w-4 h-4" />
              {isProcessing ? 'Verifying & Finalizing KYC...' : 'Submit Signature & Generate Certificate'}
            </button>
          </div>
        </div>
      )}

      {/* Mode 2: Live Camera Capture of Handwritten Ink Signature on White Paper */}
      {captureMode === 'LIVE_PAPER_CAMERA' && (
        <div className="w-full space-y-4">
          <div className="relative w-full aspect-video bg-slate-950 rounded-2xl overflow-hidden shadow-2xl border-2 border-slate-800 flex items-center justify-center">
            {cameraState === 'IDLE' && (
              <div className="flex flex-col items-center justify-center p-6 text-center space-y-4">
                <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800 text-slate-400">
                  <VideoOff className="w-9 h-9" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-white">Camera Standby (Hardware Off)</p>
                  <p className="text-xs text-slate-400 mt-1 max-w-md">
                    Sign on blank white paper with a blue or black pen, then open the camera to capture cleanly without background people in frame.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={openCamera}
                  className="flex items-center gap-2 px-6 py-3 rounded-xl font-semibold bg-sky-500 hover:bg-sky-400 text-white text-sm shadow-lg shadow-sky-500/25 transition"
                >
                  <Camera className="w-4 h-4" />
                  Open Camera for White Paper Signature
                </button>
              </div>
            )}

            {cameraState === 'STREAMING' && (
              <>
                <video
                  ref={videoRef}
                  autoPlay
                  playsInline
                  muted
                  className="w-full h-full object-cover"
                />
                <div className="pointer-events-none absolute inset-0 flex items-center justify-center p-6">
                  <div className="w-[82%] aspect-[16/6] border-2 border-sky-400 rounded-xl bg-transparent shadow-[0_0_0_9999px_rgba(2,6,23,0.68)] relative flex items-center justify-center">
                    <span className="text-[11px] font-semibold tracking-wide text-sky-300 bg-slate-950/75 px-3 py-1 rounded-full border border-sky-500/30">
                      Align White Paper Signature Box Inside Frame
                    </span>
                  </div>
                </div>
              </>
            )}

            {cameraState === 'REVIEWING' && snapshotUrl && (
              <div className="relative w-full h-full">
                <img src={snapshotUrl} alt="Captured Paper Signature" className="w-full h-full object-cover" />
                {isProcessing ? (
                  <div className="absolute inset-0 bg-slate-950/35">
                    <div className="absolute inset-x-0 h-1 bg-sky-400 shadow-[0_0_20px_4px_rgba(56,189,248,0.85)] animate-scan-sweep" />
                    <div className="absolute inset-0 flex items-center justify-center">
                      <div className="bg-slate-950/85 border border-sky-500/40 px-4 py-2 rounded-full flex items-center gap-2 text-xs font-semibold text-sky-300">
                        <ScanLine className="w-4 h-4 animate-pulse" />
                        Inspecting Signature Authenticity...
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="absolute inset-0 bg-slate-950/60 flex flex-col items-center justify-center gap-3 p-4 text-center">
                    {hasError && (
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-rose-300 bg-rose-500/15 px-3 py-1 rounded-full border border-rose-500/30">
                        <ShieldAlert className="w-4 h-4" />
                        Capture rejected — review message above and retake
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={handleRetakePaper}
                      className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-xs font-semibold bg-sky-500 hover:bg-sky-400 text-white shadow-lg transition"
                    >
                      <RotateCcw className="w-4 h-4" />
                      Reopen Camera & Retake
                    </button>
                  </div>
                )}
              </div>
            )}

            {camError && (
              <div className="absolute bottom-3 inset-x-4 bg-rose-500/15 border border-rose-500/40 rounded-xl p-2.5 text-xs text-rose-300 text-center">
                {camError}
              </div>
            )}
          </div>

          {cameraState === 'STREAMING' && (
            <div className="flex items-center justify-center gap-3">
              <button
                type="button"
                onClick={() => {
                  stopCamera();
                  setCameraState('IDLE');
                }}
                className="px-4 py-2.5 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-300 transition"
              >
                Turn Off Camera
              </button>
              <button
                type="button"
                onClick={capturePaperSignature}
                disabled={isProcessing}
                className="flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-semibold bg-sky-500 hover:bg-sky-400 text-white shadow-lg shadow-sky-500/20 transition"
              >
                <Camera className="w-4 h-4" />
                Capture Paper Signature & Verify
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
