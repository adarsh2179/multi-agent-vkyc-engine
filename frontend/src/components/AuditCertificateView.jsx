import React from 'react';
import { ShieldCheck, CheckCircle2, AlertOctagon, Download, Award, MapPin, ShieldAlert, Zap, UserCheck } from 'lucide-react';
import { API_BASE } from '../services/api';

/**
 * AuditCertificateView
 * Regulatory-grade compliance certificate view with side-by-side biometric portrait verification,
 * Risk Score breakdown, Dual IP-GPS validation, and SHA-256 signature.
 */
export default function AuditCertificateView({ certificate, faceMatch, onReset }) {
  if (!certificate) return null;

  const isApproved = certificate.decision === 'AUTO_APPROVED';
  const isReview = certificate.decision === 'MANUAL_REVIEW';
  const isRejected = certificate.decision === 'REJECTED';
  const telem = certificate.anti_spoof_telemetry || {};

  const resolveVaultUrl = (path) => {
    if (!path) return null;
    return path.startsWith('http') ? path : `${API_BASE}${path}`;
  };

  const selfieSrc = resolveVaultUrl(certificate.selfie_url);
  const idCropSrc = resolveVaultUrl(certificate.id_face_crop_url);
  const signatureSrc = resolveVaultUrl(certificate.signature_url);
  const isSebiTrack = certificate.kyc_track === 'CAPITAL_MARKETS_SEBI';
  const trackLabel = isSebiTrack
    ? 'Capital Markets & Wealth e-KYC (SEBI / CKYC / KRA)'
    : 'Banking & Fintech Video KYC (RBI V-CIP Sec. 18)';

  return (
    <div className="w-full max-w-3xl mx-auto bg-slate-900 border border-slate-800 rounded-3xl p-6 sm:p-8 shadow-2xl space-y-6">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-slate-800 pb-6">
        <div className="flex items-center gap-4">
          <div className={`p-3 rounded-2xl border ${
            isApproved
              ? 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30'
              : isRejected
              ? 'bg-rose-500/20 text-rose-400 border-rose-500/30'
              : 'bg-amber-500/20 text-amber-400 border-amber-500/30'
          }`}>
            {isRejected ? <ShieldAlert className="w-8 h-8" /> : <Award className="w-8 h-8" />}
          </div>
          <div>
            <h2 className="text-xl font-bold text-white tracking-tight">Video KYC Audit Certificate</h2>
            <p className="text-xs font-mono text-slate-400">ID: {certificate.certificate_id}</p>
            <p className="text-[11px] font-semibold text-sky-400 mt-0.5">{trackLabel}</p>
          </div>
        </div>

        <span className={`px-4 py-1.5 rounded-full text-xs font-bold tracking-wider uppercase border ${
          isApproved
            ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
            : isRejected
            ? 'bg-rose-500/10 text-rose-400 border-rose-500/30'
            : 'bg-amber-500/10 text-amber-400 border-amber-500/30'
        }`}>
          {certificate.decision}
        </span>
      </div>

      {/* RBI Section 18 Maker-Checker Officer Review Notice */}
      {isReview && (
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-2xl p-4 flex items-start gap-3 text-xs text-amber-200">
          <Award className="w-5 h-5 text-amber-400 flex-shrink-0 mt-0.5" />
          <div>
            <p className="font-bold text-amber-300 uppercase tracking-wider mb-0.5">
              RBI V-CIP Section 18: Escalated to Authorized Bank Official (Maker-Checker)
            </p>
            <p className="text-amber-100/90 leading-relaxed">
              Your documents, sovereign Indian location, and live biometric checks passed. Because the ID card portrait shows
              explainable appearance or card-aging variance (such as hairstyle, facial hair, or laminated glare), the dossier
              has been queued for final officer sign-off rather than automated rejection.
            </p>
          </div>
        </div>
      )}

      {/* Side-by-Side Biometric Portrait & Signature Comparison */}
      {(selfieSrc || idCropSrc || signatureSrc) && (
        <div className="bg-slate-950/60 p-4 rounded-2xl border border-slate-800">
          <p className="text-xs font-semibold text-slate-300 mb-3 flex items-center gap-2">
            <UserCheck className="w-4 h-4 text-sky-400" />
            {signatureSrc
              ? '1:1 Biometric & Specimen Signature Evidence (Selfie vs ID Portrait + SEBI Signature)'
              : '1:1 Biometric Visual Verification (Live Selfie vs Cropped ID Card Portrait)'}
          </p>
          <div className={`grid gap-4 mx-auto ${signatureSrc ? 'grid-cols-1 sm:grid-cols-3 max-w-2xl' : 'grid-cols-2 max-w-md'}`}>
            <div className="text-center space-y-1.5">
              <div className="aspect-square rounded-xl overflow-hidden bg-slate-900 border border-slate-800">
                {selfieSrc ? (
                  <img src={selfieSrc} alt="Live Selfie" className="w-full h-full object-cover" />
                ) : (
                  <div className="w-full h-full flex items-center justify-center text-xs text-slate-500">N/A</div>
                )}
              </div>
              <p className="text-[11px] font-medium text-slate-400">Live Reference Selfie</p>
            </div>
            <div className="text-center space-y-1.5">
              <div className="aspect-square rounded-xl overflow-hidden bg-slate-900 border border-slate-800">
                {idCropSrc ? (
                  <img src={idCropSrc} alt="ID Portrait Crop" className="w-full h-full object-cover" />
                ) : (
                  <div className="w-full h-full flex items-center justify-center text-xs text-slate-500">N/A</div>
                )}
              </div>
              <p className="text-[11px] font-medium text-slate-400">Extracted ID Portrait</p>
            </div>
            {signatureSrc && (
              <div className="text-center space-y-1.5">
                <div className="aspect-square rounded-xl overflow-hidden bg-white border border-slate-700 p-2 flex items-center justify-center">
                  <img src={signatureSrc} alt="Specimen Signature" className="max-w-full max-h-full object-contain" />
                </div>
                <p className="text-[11px] font-medium text-violet-300">
                  Specimen Signature ({certificate.signature_verified ? 'Verified' : 'Flagged'})
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Summary Metrics Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="bg-slate-950/60 p-4 rounded-2xl border border-slate-800">
          <p className="text-xs text-slate-400 font-medium">Biometric Match</p>
          <div className="mt-1 flex items-baseline gap-1.5">
            <span className={`text-2xl font-bold ${certificate.biometric_similarity >= 75 ? 'text-sky-400' : certificate.biometric_similarity >= 35 ? 'text-amber-400' : 'text-rose-400'}`}>
              {certificate.biometric_similarity}%
            </span>
          </div>
          <div className="w-full bg-slate-800 h-1.5 rounded-full mt-2 overflow-hidden">
            <div
              className={`h-full rounded-full ${certificate.biometric_similarity >= 75 ? 'bg-sky-500' : certificate.biometric_similarity >= 35 ? 'bg-amber-500' : 'bg-rose-500'}`}
              style={{ width: `${Math.min(100, certificate.biometric_similarity)}%` }}
            />
          </div>
          <p className="text-[10px] font-mono text-slate-500 mt-1.5 truncate">
            {certificate.matcher_engine || 'OPENCV_SFACE_128D_YUNET'}
          </p>
        </div>

        <div className="bg-slate-950/60 p-4 rounded-2xl border border-slate-800">
          <p className="text-xs text-slate-400 font-medium">Fraud Risk Score</p>
          <div className="mt-1 flex items-baseline gap-1.5">
            <span className={`text-2xl font-bold ${certificate.risk_score < 20 ? 'text-emerald-400' : certificate.risk_score < 50 ? 'text-amber-400' : 'text-rose-400'}`}>
              {certificate.risk_score ?? 0}
            </span>
            <span className="text-xs text-slate-400">/ 100</span>
          </div>
          <p className="text-[11px] text-slate-400 mt-1">0 = Safe, 100 = Fraud</p>
        </div>

        <div className="bg-slate-950/60 p-4 rounded-2xl border border-slate-800">
          <p className="text-xs text-slate-400 font-medium">Verified Holder</p>
          <p className="mt-1 text-base font-bold text-white truncate">{certificate.user_name}</p>
          <p className="text-[11px] font-mono text-slate-400 mt-1">PAN: {certificate.masked_pan || 'N/A'}</p>
          <p className="text-[11px] font-mono text-slate-400">UID: {certificate.masked_aadhaar || 'N/A'}</p>
        </div>

        <div className="bg-slate-950/60 p-4 rounded-2xl border border-slate-800">
          <p className="text-xs text-slate-400 font-medium">Dual IP-GPS Audit</p>
          <div className={`mt-1 flex items-center gap-1.5 text-xs font-semibold ${certificate.geolocation?.is_within_jurisdiction ? 'text-emerald-400' : 'text-rose-400'}`}>
            <MapPin className="w-3.5 h-3.5" />
            <span>{certificate.geolocation?.ip_country_code || 'IN'} Verified</span>
          </div>
          <p className="text-[11px] font-mono text-slate-400 mt-1">
            {certificate.geolocation?.latitude?.toFixed(3)}, {certificate.geolocation?.longitude?.toFixed(3)}
          </p>
          <p className="text-[10px] text-slate-500 mt-0.5">
            {certificate.geolocation?.vpn_or_proxy_detected ? 'VPN/Proxy Flagged' : 'Clean ISP Network'}
          </p>
        </div>
      </div>

      {/* Photometric & Temporal Telemetry Strip */}
      {telem && Object.keys(telem).length > 0 && (
        <div className="bg-slate-950/80 px-4 py-3 rounded-2xl border border-slate-800 flex flex-wrap items-center justify-between gap-3 text-xs">
          <span className="flex items-center gap-1.5 text-cyan-400 font-semibold">
            <Zap className="w-4 h-4" />
            Presentation Attack Defense (PAD):
          </span>
          <span className="text-slate-300 font-mono">Burst Frames: {telem.frames_evaluated || 1}</span>
          <span className="text-slate-300 font-mono">Best IQA: {telem.best_frame_iqa || 'N/A'}</span>
          <span className="text-slate-300 font-mono">Photometric Delta: {telem.photometric_reflection_score ?? 'N/A'}</span>
          <span className="text-slate-300 font-mono">FFT Peak: {telem.moire_peak_ratio ?? 'N/A'}</span>
        </div>
      )}

      {/* Audit Checklist Reasons */}
      <div className="bg-slate-950/40 p-5 rounded-2xl border border-slate-800/80">
        <h3 className="text-sm font-semibold text-slate-200 mb-3 flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-sky-400" />
          Autonomous Multi-Agent Evaluation Trail
        </h3>
        <ul className="space-y-2">
          {certificate.reasons?.map((reason, idx) => (
            <li key={idx} className="flex items-start gap-2.5 text-xs text-slate-300">
              {isRejected && idx === 0 ? (
                <AlertOctagon className="w-4 h-4 text-rose-400 mt-0.5 flex-shrink-0" />
              ) : (
                <CheckCircle2 className="w-4 h-4 text-emerald-400 mt-0.5 flex-shrink-0" />
              )}
              <span>{reason}</span>
            </li>
          ))}
        </ul>
      </div>

      {/* Cryptographic SHA-256 Signature Footer */}
      <div className="p-4 bg-slate-950 rounded-2xl border border-slate-800 space-y-1">
        <div className="flex items-center justify-between text-xs text-slate-400">
          <span className="font-semibold text-slate-300">Cryptographic SHA-256 Digital Signature:</span>
          <span>WORM Audit Compliance</span>
        </div>
        <p className="text-[11px] font-mono text-emerald-400/90 break-all select-all bg-slate-900/80 p-2 rounded-lg border border-slate-800">
          {certificate.sha256_digital_signature}
        </p>
      </div>

      {/* Action Buttons */}
      <div className="flex items-center justify-end gap-3 pt-2">
        <button
          onClick={onReset}
          className="px-5 py-2.5 rounded-xl text-sm font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 transition"
        >
          Verify Another Customer
        </button>
        <button
          onClick={() => {
            window.open(`${API_BASE}/api/v1/session/${certificate.session_id}/download-pdf`, '_blank');
          }}
          className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold bg-sky-500 hover:bg-sky-400 text-white shadow-lg shadow-sky-500/20 transition"
        >
          <Download className="w-4 h-4" />
          Download Official RBI Dossier (PDF)
        </button>
      </div>
    </div>
  );
}
