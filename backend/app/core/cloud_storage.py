"""
Enterprise Video KYC - Cloud Storage & Audit Store Adapter
Dual-mode:
1. Real AWS S3 + DynamoDB (Production Mode via boto3) with Decimal sanitization & TTL
2. Local Ephemeral Storage & In-Memory Store (Zero-Cost Development Mode)
Supports atomic session rollback and physical PII artifact purging on timeout.
"""

import shutil
import time
from decimal import Decimal
from pathlib import Path
from typing import Optional, Dict, Any
from app.config import get_settings


def _to_dynamo_safe(obj: Any) -> Any:
    """Recursively converts Python floats to Decimal for AWS DynamoDB compatibility."""
    if isinstance(obj, float):
        return Decimal(str(round(obj, 6)))
    if isinstance(obj, dict):
        return {k: _to_dynamo_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_dynamo_safe(v) for v in obj]
    return obj


def _from_dynamo_safe(obj: Any) -> Any:
    """Recursively converts DynamoDB Decimal instances back to standard Python floats."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: _from_dynamo_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_from_dynamo_safe(v) for v in obj]
    return obj


class StorageVaultAdapter:
    """
    Unified storage client handling KYC snapshots, cropped biometric photos,
    distributed session state, and secure rollback purging.
    """

    def __init__(self):
        self.settings = get_settings()
        self.use_mock = self.settings.USE_MOCK_AWS

        self.local_vault_dir = Path("storage/vault")
        self.local_vault_dir.mkdir(parents=True, exist_ok=True)
        self.memory_db: Dict[str, Dict[str, Any]] = {}

        self.s3_client = None
        self.dynamo_client = None

        if not self.use_mock:
            import boto3
            client_kwargs = {"region_name": self.settings.AWS_REGION}
            if self.settings.AWS_ACCESS_KEY_ID and self.settings.AWS_SECRET_ACCESS_KEY:
                client_kwargs["aws_access_key_id"] = self.settings.AWS_ACCESS_KEY_ID
                client_kwargs["aws_secret_access_key"] = self.settings.AWS_SECRET_ACCESS_KEY
            self.s3_client = boto3.client("s3", **client_kwargs)
            self.dynamo_client = boto3.resource("dynamodb", **client_kwargs)

    def save_image(self, session_id: str, file_name: str, image_bytes: bytes) -> str:
        """Saves image to encrypted S3 bucket or local vault, returning backend proxy path."""
        key = f"{session_id}/{file_name}"

        if not self.use_mock and self.s3_client:
            self.s3_client.put_object(
                Bucket=self.settings.S3_BUCKET_NAME,
                Key=key,
                Body=image_bytes,
                ContentType="image/jpeg",
                ServerSideEncryption="AES256"
            )
            return f"/api/v1/vault/{session_id}/{file_name}"
        else:
            session_dir = self.local_vault_dir / session_id
            session_dir.mkdir(parents=True, exist_ok=True)
            file_path = session_dir / file_name
            with open(file_path, "wb") as f:
                f.write(image_bytes)
            return f"/api/v1/vault/{session_id}/{file_name}"

    def load_image(self, session_id: str, file_name: str) -> Optional[bytes]:
        """Reads image bytes seamlessly from either private S3 vault or local ephemeral storage."""
        key = f"{session_id}/{file_name}"
        if not self.use_mock and self.s3_client:
            try:
                obj = self.s3_client.get_object(
                    Bucket=self.settings.S3_BUCKET_NAME,
                    Key=key,
                )
                return obj["Body"].read()
            except Exception:
                return None
        file_path = self.local_vault_dir / session_id / file_name
        if file_path.exists():
            return file_path.read_bytes()
        return None

    def save_session_state(self, session_id: str, data: Dict[str, Any]):
        """Persists session state to DynamoDB (with TTL and Decimal safety) or memory store."""
        ttl_epoch = int(time.time()) + 86400
        payload = {**data, "session_id": session_id, "ttl_epoch": ttl_epoch}

        if not self.use_mock and self.dynamo_client:
            table = self.dynamo_client.Table(self.settings.DYNAMODB_TABLE_NAME)
            safe_item = _to_dynamo_safe(payload)
            table.put_item(Item=safe_item)
        else:
            if session_id not in self.memory_db:
                self.memory_db[session_id] = {}
            self.memory_db[session_id].update(payload)

    def get_session_state(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves session state cleanly."""
        if not self.use_mock and self.dynamo_client:
            table = self.dynamo_client.Table(self.settings.DYNAMODB_TABLE_NAME)
            response = table.get_item(Key={"session_id": session_id})
            item = response.get("Item")
            return _from_dynamo_safe(item) if item else None
        else:
            return self.memory_db.get(session_id)

    def delete_session_artifacts(self, session_id: str):
        """
        Purges all temporary PII images (selfies, ID cards) from local vault or S3
        when a session times out or rolls back for security compliance.
        """
        if not self.use_mock and self.s3_client:
            resp = self.s3_client.list_objects_v2(
                Bucket=self.settings.S3_BUCKET_NAME,
                Prefix=f"{session_id}/"
            )
            objects = [{"Key": obj["Key"]} for obj in resp.get("Contents", [])]
            if objects:
                self.s3_client.delete_objects(
                    Bucket=self.settings.S3_BUCKET_NAME,
                    Delete={"Objects": objects}
                )
        else:
            session_dir = self.local_vault_dir / session_id
            if session_dir.exists() and session_dir.is_dir():
                shutil.rmtree(session_dir, ignore_errors=True)


storage_vault = StorageVaultAdapter()
