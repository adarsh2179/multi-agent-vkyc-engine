import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { Shield, User, Camera, FileCheck, Award, ArrowRight, AlertCircle, Clock, PenTool, Building2, TrendingUp } from 'lucide-react';
import CameraOverlay from './components/CameraOverlay';
import SignatureStep from './components/SignatureStep';
import AuditCertificateView from './components/AuditCertificateView';
import {
  startSession,
  rollbackSession,
  submitConsent,
  getLivenessChallenge,
  submitLivenessSelfie,
  uploadDocument,
  uploadSignature,
  finalizeAudit
} from './services/api';

const STEP_TIMEOUT_SECONDS = 90;

const KYC_TRACK_OPTIONS = [
  {
    id: 'BANKING_RBI_VCIP',
    title: 'Banking & Fintech Video KYC',
    regulation: 'RBI V-CIP — Master Direction Section 18',
    examples: 'HDFC, ICICI, SBI, Kotak, Paytm, Razorpay, Slice',
    signaturePolicy: 'Signature Skipped (Selfie + PAN + Aadhaar sufficient)',
    badgeClass: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
    icon: Building2,
  },
  {
    id: 'CAPITAL_MARKETS_SEBI',
    title: 'Capital Markets & Wealth e-KYC',
    regulation: 'SEBI / CKYC / KRA Guidelines',
    examples: 'Zerodha, Groww, Upstox, Mutual Funds, Demat, Investment Banks',
    signaturePolicy: 'Specimen Signature Mandatory (Matched vs PAN)',
    badgeClass: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
    icon: TrendingUp,
  },
];

export default function App() {
  const [kycTrack, setKycTrack] = useState('BANKING_RBI_VCIP');
  const [currentStepIndex, setCurrentStepIndex] = useState(0);
  const [fullName, setFullName] = useState('');
  const [sessionId, setSessionId] = useState(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [errorMessage, setErrorMessage] = useState(null);
  const [secondsLeft, setSecondsLeft] = useState(STEP_TIMEOUT_SECONDS);

  const [challengeAction, setChallengeAction] = useState('Look at camera and blink twice');
  const [certificateData, setCertificateData] = useState(null);
  const [faceMatchData, setFaceMatchData] = useState(null);

  const STEPS = useMemo(() => {
    const core = [
      { id: 'CONSENT', title: 'Consent & Geo', icon: User },
      { id: 'LIVENESS', title: 'Live Biometrics', icon: Camera },
      { id: 'PAN', title: 'PAN Card', icon: FileCheck },
      { id: 'AADHAAR', title: 'Aadhaar Card', icon: FileCheck },
    ];
    if (kycTrack === 'CAPITAL_MARKETS_SEBI') {
      core.push({ id: 'SIGNATURE', title: 'Signature', icon: PenTool });
    }
    core.push({ id: 'CERTIFICATE', title: 'Audit Report', icon: Award });
    return core;
  }, [kycTrack]);

  const currentStepId = STEPS[currentStepIndex]?.id || 'CONSENT';
  const isTimedStep = ['LIVENESS', 'PAN', 'AADHAAR', 'SIGNATURE'].includes(currentStepId);

  const triggerRollback = useCallback(async (reasonMessage, skipApiRollback = false) => {
    const activeId = sessionId;
    setCurrentStepIndex(0);
    setSessionId(null);
    setCertificateData(null);
    setFaceMatchData(null);
    setIsProcessing(false);
    setSecondsLeft(STEP_TIMEOUT_SECONDS);
    setErrorMessage(reasonMessage);
    if (activeId && !skipApiRollback) {
      await rollbackSession(activeId, reasonMessage);
    }
  }, [sessionId]);

  // Step Inactivity Countdown Timer for Active Verification Steps
  useEffect(() => {
    if (!isTimedStep || !sessionId) return;

    const timer = setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          clearInterval(timer);
          triggerRollback(
            `Session Rolled Back: Step exceeded the ${STEP_TIMEOUT_SECONDS}-second inactivity timer. All temporary selfies and document captures have been securely purged.`
          );
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(timer);
  }, [isTimedStep, sessionId, triggerRollback]);

  const handleStartConsent = async (e) => {
    e.preventDefault();
    if (!fullName.trim()) return;

    setIsProcessing(true);
    setErrorMessage(null);

    try {
      const session = await startSession(fullName, kycTrack);
      setSessionId(session.session_id);

      let geo = { latitude: 19.0760, longitude: 72.8777, accuracy: 10.0 };
      if (navigator.geolocation) {
        try {
          const position = await new Promise((res, rej) =>
            navigator.geolocation.getCurrentPosition(res, rej, { timeout: 6000, enableHighAccuracy: true })
          );
          geo = {
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
            accuracy: position.coords.accuracy,
          };
        } catch (geoErr) {
          console.warn('Geolocation sensor fallback to Indian sovereign jurisdiction:', geoErr);
        }
      }

      const isInsideIndia = (geo.latitude >= 8.0 && geo.latitude <= 37.5) && (geo.longitude >= 68.0 && geo.longitude <= 97.5);
      if (!isInsideIndia) {
        throw new Error('Sovereign Jurisdiction Rejection: Under RBI V-CIP Direction Section 18, customer must be physically located within India to proceed.');
      }

      await submitConsent(session.session_id, fullName, geo, kycTrack);

      const chal = await getLivenessChallenge(session.session_id);
      if (chal && chal.action_type) {
        setChallengeAction(chal.action_type.replace(/_/g, ' '));
      }

      setSecondsLeft(STEP_TIMEOUT_SECONDS);
      setCurrentStepIndex(1);
    } catch (err) {
      setErrorMessage(err.message || 'Error initializing KYC session.');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleStepError = (err, defaultMsg) => {
    if (err.status === 403) {
      // Strike 2 Third-Party Proxy Termination (backend already purged vault artifacts)
      triggerRollback(err.message, true);
      return;
    }
    if (err.status === 408 || err.status === 410) {
      triggerRollback(err.message, false);
      return;
    }
    setErrorMessage(err.message || defaultMsg);
  };

  const handleLivenessCapture = async (frameBlobs, challengeBlob) => {
    setIsProcessing(true);
    setErrorMessage(null);
    try {
      await submitLivenessSelfie(sessionId, frameBlobs, challengeBlob);
      setSecondsLeft(STEP_TIMEOUT_SECONDS);
      setCurrentStepIndex(2);
    } catch (err) {
      handleStepError(err, 'Liveness capture failed. Please retake.');
    } finally {
      setIsProcessing(false);
    }
  };

  const handlePanCapture = async (blob) => {
    setIsProcessing(true);
    setErrorMessage(null);
    try {
      await uploadDocument(sessionId, 'PAN_CARD', blob);
      setSecondsLeft(STEP_TIMEOUT_SECONDS);
      setCurrentStepIndex(3);
    } catch (err) {
      handleStepError(err, 'PAN card inspection failed.');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleAadhaarCapture = async (blob) => {
    setIsProcessing(true);
    setErrorMessage(null);
    try {
      await uploadDocument(sessionId, 'AADHAAR_CARD', blob);
      if (kycTrack === 'CAPITAL_MARKETS_SEBI') {
        setSecondsLeft(STEP_TIMEOUT_SECONDS);
        setCurrentStepIndex(4);
      } else {
        const finalReport = await finalizeAudit(sessionId);
        setCertificateData(finalReport.certificate);
        setFaceMatchData(finalReport.face_match);
        setCurrentStepIndex(4);
      }
    } catch (err) {
      handleStepError(err, 'Aadhaar inspection or audit finalization failed.');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleSignatureCapture = async (blob, captureMode) => {
    setIsProcessing(true);
    setErrorMessage(null);
    try {
      await uploadSignature(sessionId, blob, captureMode);
      const finalReport = await finalizeAudit(sessionId);
      setCertificateData(finalReport.certificate);
      setFaceMatchData(finalReport.face_match);
      setCurrentStepIndex(5);
    } catch (err) {
      handleStepError(err, 'Specimen signature verification or final audit failed.');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleReset = () => {
    setCurrentStepIndex(0);
    setSessionId(null);
    setCertificateData(null);
    setFaceMatchData(null);
    setErrorMessage(null);
    setSecondsLeft(STEP_TIMEOUT_SECONDS);
  };

  const formatTimer = (sec) => {
    const mins = Math.floor(sec / 60);
    const rem = sec % 60;
    return `${String(mins).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
  };

  const isUrgent = isTimedStep && secondsLeft <= 25;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col justify-between p-4 sm:p-6 lg:p-8">
      {/* Top Header */}
      <header className="max-w-5xl mx-auto w-full flex items-center justify-between pb-6 border-b border-slate-900">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-sky-500/10 border border-sky-500/20 text-sky-400 rounded-xl">
            <Shield className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-white tracking-tight">Enterprise Multi-Agent Video KYC</h1>
            <p className="text-xs text-slate-400">RBI & Banking Regulatory Identity Verification Engine</p>
          </div>
        </div>

        <div className="flex items-center gap-4">
          {isTimedStep && (
            <div className={`flex items-center gap-2 px-3.5 py-1.5 rounded-xl border text-xs font-mono font-bold transition-colors ${
              isUrgent
                ? 'bg-rose-500/15 border-rose-500/40 text-rose-400 animate-pulse'
                : 'bg-slate-900 border-slate-800 text-sky-400'
            }`}>
              <Clock className="w-3.5 h-3.5" />
              <span>{formatTimer(secondsLeft)}</span>
            </div>
          )}

          {sessionId && (
            <div className="hidden sm:block text-right">
              <span className="text-[11px] font-mono text-slate-400 uppercase tracking-wider">Session ID</span>
              <p className="text-xs font-mono font-bold text-sky-400">{sessionId}</p>
            </div>
          )}
        </div>
      </header>

      {/* Stepper Progress Bar */}
      <div className="max-w-4xl mx-auto w-full my-6">
        <div className="flex items-center justify-between relative">
          {STEPS.map((step, idx) => {
            const Icon = step.icon;
            const isCompleted = idx < currentStepIndex;
            const isCurrent = idx === currentStepIndex;

            return (
              <div key={step.id} className="flex flex-col items-center z-10">
                <div
                  className={`w-10 h-10 rounded-full flex items-center justify-center font-bold text-sm transition-all ${
                    isCompleted
                      ? 'bg-emerald-500 text-white shadow-lg shadow-emerald-500/20'
                      : isCurrent
                      ? 'bg-sky-500 text-white ring-4 ring-sky-500/20 shadow-lg shadow-sky-500/30'
                      : 'bg-slate-900 text-slate-400 border border-slate-800'
                  }`}
                >
                  <Icon className="w-5 h-5" />
                </div>
                <span className={`text-[11px] mt-2 font-medium ${isCurrent ? 'text-sky-400 font-semibold' : 'text-slate-400'}`}>
                  {step.title}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Main Interactive Stage */}
      <main className="max-w-4xl mx-auto w-full flex-1 flex flex-col items-center justify-center py-4">
        {/* Inactivity Warning Banner */}
        {isUrgent && (
          <div className="w-full max-w-4xl mb-4 p-3.5 bg-amber-500/10 border border-amber-500/40 rounded-2xl flex items-center gap-3 text-amber-300 text-xs font-semibold">
            <Clock className="w-4 h-4 flex-shrink-0 text-amber-400 animate-spin" />
            <span>
              Inactivity Warning: Complete this verification step within {secondsLeft}s or the process will automatically roll back and purge temporary data.
            </span>
          </div>
        )}

        {errorMessage && (
          <div className="w-full max-w-4xl mb-4 p-4 bg-rose-500/10 border border-rose-500/30 rounded-2xl flex items-center justify-between gap-3 text-rose-400 text-sm">
            <div className="flex items-center gap-3">
              <AlertCircle className="w-5 h-5 flex-shrink-0 text-rose-500" />
              <p>{errorMessage}</p>
            </div>
            {sessionId && isTimedStep && (
              <button
                type="button"
                onClick={() => triggerRollback('Session cancelled by user.')}
                className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-xs text-slate-300 border border-slate-700 flex-shrink-0"
              >
                Reset Session
              </button>
            )}
          </div>
        )}

        {/* STEP 0: Consent Form & Regulatory Track Selection */}
        {currentStepId === 'CONSENT' && (
          <div className="w-full max-w-2xl bg-slate-900 border border-slate-800 rounded-3xl p-6 sm:p-8 shadow-2xl">
            <div className="text-center mb-6">
              <h2 className="text-xl font-bold text-white">Select Regulatory Track & Customer Identification</h2>
              <p className="text-xs text-slate-400 mt-1">
                Choose the compliance framework governing your onboarding before starting live verification.
              </p>
            </div>

            <form onSubmit={handleStartConsent} className="space-y-5">
              {/* Dual Regulatory Track Selector */}
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">
                  1. Regulatory Onboarding Track
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {KYC_TRACK_OPTIONS.map((opt) => {
                    const TrackIcon = opt.icon;
                    const selected = kycTrack === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setKycTrack(opt.id)}
                        className={`text-left p-4 rounded-2xl border transition-all flex flex-col justify-between gap-2.5 ${
                          selected
                            ? 'bg-sky-500/10 border-sky-500 ring-2 ring-sky-500/20 shadow-lg shadow-sky-500/10'
                            : 'bg-slate-950/70 border-slate-800 hover:border-slate-700'
                        }`}
                      >
                        <div className="space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className={`p-1.5 rounded-lg border ${selected ? 'bg-sky-500/20 border-sky-500/40 text-sky-300' : 'bg-slate-900 border-slate-800 text-slate-400'}`}>
                              <TrackIcon className="w-4 h-4" />
                            </span>
                            <span className={`text-[10px] font-bold uppercase tracking-wide px-2 py-0.5 rounded-full border ${opt.badgeClass}`}>
                              {opt.id === 'BANKING_RBI_VCIP' ? 'Signature Optional' : 'Signature Required'}
                            </span>
                          </div>
                          <p className="text-sm font-bold text-white leading-snug">{opt.title}</p>
                          <p className="text-[11px] font-semibold text-sky-400">{opt.regulation}</p>
                          <p className="text-[11px] text-slate-400 leading-relaxed">
                            Used by: {opt.examples}.
                          </p>
                        </div>
                        <p className="text-[10px] font-mono text-slate-300 border-t border-slate-800/80 pt-2">
                          {opt.signaturePolicy}
                        </p>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">2. Legal Full Name</label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Enter exact full name as on PAN / Aadhaar"
                  required
                  className="w-full px-4 py-3 rounded-xl bg-slate-950 border border-slate-800 text-white placeholder-slate-500 focus:outline-none focus:border-sky-500 focus:ring-1 focus:ring-sky-500 text-sm font-medium"
                />
              </div>

              <div className="p-3.5 bg-slate-950/80 rounded-xl border border-slate-800/80 text-xs text-slate-400 space-y-1.5">
                <p className="font-semibold text-slate-300">Regulatory Consent, Two-Strike Proxy & Timeout Policy:</p>
                <p>
                  You authorize live video liveness verification, biometric matching, and PII masking. Each step enforces a 90-second timer. Any third-party person entering the camera frame triggers a Strike 1 warning; a repeat violation terminates the session immediately.
                </p>
              </div>

              <button
                type="submit"
                disabled={isProcessing}
                className="w-full flex items-center justify-center gap-2 py-3 rounded-xl font-semibold bg-sky-500 hover:bg-sky-400 active:scale-95 text-white transition shadow-lg shadow-sky-500/20 text-sm"
              >
                <span>{isProcessing ? 'Verifying Jurisdiction...' : 'Proceed to Live Verification'}</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
          </div>
        )}

        {/* STEP 1: Live Biometric Liveness (key forces clean standby state per step) */}
        {currentStepId === 'LIVENESS' && (
          <CameraOverlay
            key="step-liveness"
            mode="FACE_OVAL"
            promptText="Remove eyeglasses/specs, ensure nobody else is in frame, align face in oval, and capture."
            challengeAction={challengeAction}
            onCapture={handleLivenessCapture}
            isProcessing={isProcessing}
            hasError={Boolean(errorMessage)}
          />
        )}

        {/* STEP 2: PAN Card Capture */}
        {currentStepId === 'PAN' && (
          <CameraOverlay
            key="step-pan"
            mode="ID_CARD"
            promptText="Show the FRONT SIDE of your original PAN Card (side with your photo & PAN number)."
            challengeAction="Present FRONT Side of Physical PAN Card"
            onCapture={handlePanCapture}
            isProcessing={isProcessing}
            hasError={Boolean(errorMessage)}
          />
        )}

        {/* STEP 3: Aadhaar Card Capture */}
        {currentStepId === 'AADHAAR' && (
          <CameraOverlay
            key="step-aadhaar"
            mode="ID_CARD"
            promptText="Show the FRONT SIDE of your original Aadhaar Card (side with your photo & Aadhaar number)."
            challengeAction="Present FRONT Side of Physical Aadhaar Card"
            onCapture={handleAadhaarCapture}
            isProcessing={isProcessing}
            hasError={Boolean(errorMessage)}
          />
        )}

        {/* STEP 4 (SEBI Track Only): Specimen Signature Capture */}
        {currentStepId === 'SIGNATURE' && (
          <SignatureStep
            onCapture={handleSignatureCapture}
            isProcessing={isProcessing}
            hasError={Boolean(errorMessage)}
          />
        )}

        {/* FINAL STEP: Immutable Audit Certificate View */}
        {currentStepId === 'CERTIFICATE' && (
          <AuditCertificateView
            certificate={certificateData}
            faceMatch={faceMatchData}
            onReset={handleReset}
          />
        )}
      </main>

      {/* Footer */}
      <footer className="max-w-5xl mx-auto w-full pt-6 border-t border-slate-900 text-center text-xs text-slate-400">
        Enterprise Cloud-Native Architecture • FastAPI Multi-Agent Engine • React & Photometric Anti-Spoofing • Zero-Cost Cloud Deployment
      </footer>
    </div>
  );
}
