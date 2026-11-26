/**
 * Video KYC API Client
 * Connects React Frontend with FastAPI Multi-Agent Backend
 */

export const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export async function startSession(fullName, kycTrack = 'BANKING_RBI_VCIP') {
  const formData = new FormData();
  formData.append('user_full_name', fullName);
  formData.append('kyc_track', kycTrack);

  const res = await fetch(`${API_BASE}/api/v1/session/start`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(err.detail || 'Failed to initiate KYC session.');
    error.status = res.status;
    throw error;
  }
  return res.json();
}

export async function rollbackSession(sessionId, reason = 'Inactivity timeout') {
  if (!sessionId) return;
  const formData = new FormData();
  formData.append('reason', reason);

  const res = await fetch(`${API_BASE}/api/v1/session/${sessionId}/rollback`, {
    method: 'POST',
    body: formData,
  }).catch(() => null);
  return res && res.ok ? res.json() : null;
}

export async function submitConsent(sessionId, fullName, geo, kycTrack = 'BANKING_RBI_VCIP') {
  const res = await fetch(`${API_BASE}/api/v1/session/${sessionId}/consent`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: sessionId,
      user_full_name: fullName,
      kyc_track: kycTrack,
      geolocation: {
        latitude: geo.latitude || 19.0760,
        longitude: geo.longitude || 72.8777,
        accuracy_meters: geo.accuracy || 10.0,
        is_within_jurisdiction: true,
      },
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(err.detail || 'Failed to record consent and geolocation.');
    error.status = res.status;
    throw error;
  }
  return res.json();
}

export async function getLivenessChallenge(sessionId) {
  const res = await fetch(`${API_BASE}/api/v1/session/${sessionId}/challenge`);
  if (!res.ok) throw new Error('Failed to fetch liveness challenge.');
  return res.json();
}

export async function submitLivenessSelfie(sessionId, frameBlobs, challengeBlob = null) {
  const formData = new FormData();
  const blobs = Array.isArray(frameBlobs) ? frameBlobs : [frameBlobs];

  blobs.forEach((blob, idx) => {
    formData.append('frames', blob, `burst_frame_${idx}.jpg`);
  });

  if (challengeBlob) {
    formData.append('challenge_frame', challengeBlob, 'challenge_motion.jpg');
  }

  const res = await fetch(`${API_BASE}/api/v1/session/${sessionId}/verify-liveness`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(err.detail || 'Liveness selfie verification failed.');
    error.status = res.status;
    throw error;
  }
  return res.json();
}

export async function uploadDocument(sessionId, docType, imageBlob) {
  const formData = new FormData();
  formData.append('document_type', docType);
  formData.append('document_file', imageBlob, `${docType.toLowerCase()}.jpg`);

  const res = await fetch(`${API_BASE}/api/v1/session/${sessionId}/upload-document`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(err.detail || 'Document inspection failed.');
    error.status = res.status;
    throw error;
  }
  return res.json();
}

export async function uploadSignature(sessionId, signatureBlob, captureMode = 'CANVAS_PAD') {
  const formData = new FormData();
  formData.append('capture_mode', captureMode);
  formData.append('signature_file', signatureBlob, 'specimen_signature.jpg');

  const res = await fetch(`${API_BASE}/api/v1/session/${sessionId}/upload-signature`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(err.detail || 'Specimen signature verification failed.');
    error.status = res.status;
    throw error;
  }
  return res.json();
}

export async function finalizeAudit(sessionId) {
  const res = await fetch(`${API_BASE}/api/v1/session/${sessionId}/finalize-audit`, {
    method: 'POST',
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(err.detail || 'Failed to finalize KYC audit.');
    error.status = res.status;
    throw error;
  }
  return res.json();
}
