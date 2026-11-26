"""
Enterprise Video KYC - Host / Orchestrator Agent
Manages session state progression across Banking (RBI V-CIP) and Capital Markets (SEBI/CKYC),
enforces strict step inactivity timeouts, executes Two-Strike Third-Party Proxy Termination,
and handles secure artifact purging.
"""

import time
import uuid
from typing import Dict, Any
from app.schemas.kyc import KYCStep, KYCTrack, LivenessChallenge
from app.core.cloud_storage import storage_vault


class OrchestratorAgent:
    """Coordinates the entire multi-agent Video KYC workflow."""

    STEP_TIMEOUT_SECONDS = 90
    SERVER_GRACE_SECONDS = 5
    MAX_PROXY_STRIKES = 2  # Strike 1 = Formal Warning | Strike 2 = Immediate Termination

    def __init__(self):
        pass

    def create_session(
        self,
        user_full_name: str,
        kyc_track: KYCTrack = KYCTrack.BANKING_RBI_VCIP
    ) -> Dict[str, Any]:
        """Initializes a new KYC session state with track policy and step timer."""
        session_id = f"VKYC-{uuid.uuid4().hex[:8].upper()}"
        now = time.time()
        signature_required = (kyc_track == KYCTrack.CAPITAL_MARKETS_SEBI)

        initial_state = {
            "session_id": session_id,
            "user_full_name": user_full_name,
            "kyc_track": kyc_track.value,
            "signature_required": signature_required,
            "current_step": KYCStep.INITIATED.value,
            "created_at": now,
            "step_started_at": now,
            "step_timeout_seconds": self.STEP_TIMEOUT_SECONDS,
            "multi_face_strikes": 0,
            "liveness_passed": False,
            "pan_verified": False,
            "aadhaar_verified": False,
            "signature_verified": False,
            "rolled_back": False,
            "terminated": False,
            "rollback_reason": None,
            "audit_certificate": None
        }
        storage_vault.save_session_state(session_id, initial_state)
        return initial_state

    def record_proxy_strike(self, session_id: str, step_name: str) -> Dict[str, Any]:
        """
        Implements Two-Strike Zero-Trust Escalation for third-party frame intrusion:
        - Strike 1: Rejects frame and issues explicit regulatory warning.
        - Strike 2: Immediately terminates session, purges all PII vault data, and blocks progress.
        """
        session_data = storage_vault.get_session_state(session_id) or {"session_id": session_id}
        strikes = int(session_data.get("multi_face_strikes", 0)) + 1
        session_data["multi_face_strikes"] = strikes

        if strikes >= self.MAX_PROXY_STRIKES:
            reason = (
                f"SESSION TERMINATED (Strike {strikes} of {self.MAX_PROXY_STRIKES}): "
                f"Repeated third-party presence detected during {step_name}. "
                f"Under RBI/SEBI V-KYC compliance rules, all temporary captures have been purged."
            )
            storage_vault.delete_session_artifacts(session_id)
            session_data.update({
                "current_step": KYCStep.TERMINATED.value,
                "terminated": True,
                "rolled_back": True,
                "rollback_reason": reason,
                "liveness_passed": False,
                "pan_result": None,
                "aadhaar_result": None,
                "signature_result": None,
                "selfie_url": None
            })
            storage_vault.save_session_state(session_id, session_data)
            return {"strike_count": strikes, "terminated": True, "detail": reason}

        storage_vault.save_session_state(session_id, session_data)
        warning_msg = (
            f"WARNING (Strike 1 of {self.MAX_PROXY_STRIKES}): Another person was detected in the camera frame during {step_name}. "
            f"Only the applicant may appear on camera. If another person enters the frame again, this KYC session will be terminated immediately."
        )
        return {"strike_count": strikes, "terminated": False, "detail": warning_msg}

    def issue_liveness_challenge(self, session_id: str) -> LivenessChallenge:
        """Generates a randomized anti-replay challenge action + resets step timer."""
        challenges = [
            {"action": "BLINK_TWICE", "target": "2_BLINKS"},
            {"action": "TURN_HEAD_LEFT", "target": "YAW_-25_DEG"},
            {"action": "TURN_HEAD_RIGHT", "target": "YAW_+25_DEG"},
            {"action": "SMILE_AND_NOD", "target": "EXPRESSION_SMILE"}
        ]
        selected = challenges[hash(session_id) % len(challenges)]

        session_data = storage_vault.get_session_state(session_id) or {}
        now = time.time()
        session_data["step_started_at"] = now
        if session_data:
            storage_vault.save_session_state(session_id, session_data)

        return LivenessChallenge(
            challenge_id=f"CHAL-{uuid.uuid4().hex[:6].upper()}",
            action_type=selected["action"],
            target_value=selected["target"],
            step_timeout_seconds=self.STEP_TIMEOUT_SECONDS,
            expires_at_epoch=now + self.STEP_TIMEOUT_SECONDS
        )

    def is_step_expired(self, session_id: str) -> bool:
        """Checks whether the active step exceeded the 90-second inactivity window."""
        session_data = storage_vault.get_session_state(session_id)
        if not session_data:
            return False
        step_started = float(session_data.get("step_started_at", time.time()))
        return (time.time() - step_started) > (self.STEP_TIMEOUT_SECONDS + self.SERVER_GRACE_SECONDS)

    def rollback_session(self, session_id: str, reason: str = "Session timed out due to inactivity.") -> Dict[str, Any]:
        """Purges all temporary biometric and identity artifacts and rolls back state."""
        storage_vault.delete_session_artifacts(session_id)
        session_data = storage_vault.get_session_state(session_id) or {"session_id": session_id}
        session_data.update({
            "current_step": KYCStep.ROLLED_BACK.value,
            "rolled_back": True,
            "rollback_reason": reason,
            "liveness_passed": False,
            "pan_result": None,
            "aadhaar_result": None,
            "signature_result": None,
            "selfie_url": None
        })
        storage_vault.save_session_state(session_id, session_data)
        return session_data

    def update_step(self, session_id: str, next_step: KYCStep):
        """Advances the session step and refreshes the inactivity countdown clock."""
        session_data = storage_vault.get_session_state(session_id) or {}
        session_data["current_step"] = next_step.value
        session_data["step_started_at"] = time.time()
        storage_vault.save_session_state(session_id, session_data)


orchestrator_agent = OrchestratorAgent()
