from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import threading
from dataclasses import dataclass
from pathlib import Path

REQUIRED_FIELDS = {"resource", "amount", "asset", "network", "payTo", "nonce", "issuedAt"}


@dataclass
class VerificationResult:
    ok: bool
    reason: str
    checks: dict


def canonical(receipt: dict) -> str:
    return json.dumps(receipt, separators=(",", ":"), sort_keys=True)


def sign_receipt(receipt: dict, secret: str) -> str:
    payload_b64 = base64.b64encode(canonical(receipt).encode()).decode()
    sig_hex = hmac.new(secret.encode(), payload_b64.encode(), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig_hex}"


class NonceStore:
    """Append-only file store for used receipt nonces (replay protection).

    In a distributed deployment this should be a shared, transactional store.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch()
        self._lock = threading.Lock()
        self._seen = {line.strip() for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()}

    def seen(self, nonce: str) -> bool:
        return nonce in self._seen

    def mark(self, nonce: str) -> None:
        with self._lock:
            if nonce in self._seen:
                return
            with self.path.open("a", encoding="utf-8") as f:
                f.write(nonce + "\n")
            self._seen.add(nonce)


class ReceiptVerifier:
    def __init__(self, shared_secret: str, max_age_seconds: int = 300, nonce_store=None):
        self.shared_secret = shared_secret
        self.max_age_seconds = max_age_seconds
        self.nonce_store = nonce_store

    def verify(self, *, receipt: dict, signature: str, expected_resource: str, expected_amount: int,
               expected_asset: str, expected_network: str, expected_pay_to: str, now: int | None = None) -> VerificationResult:
        checks = {}
        now = int(time.time()) if now is None else int(now)
        missing = REQUIRED_FIELDS - set(receipt.keys())
        if missing:
            return VerificationResult(False, f"missing fields: {sorted(missing)}", {"required_fields": False})

        checks["signature_valid"] = self._signature_valid(receipt, signature)
        checks["resource_bound"] = receipt.get("resource") == expected_resource
        checks["amount_bound"] = str(receipt.get("amount")) == str(expected_amount)
        checks["asset_bound"] = receipt.get("asset") == expected_asset
        checks["network_bound"] = receipt.get("network") == expected_network
        checks["pay_to_bound"] = receipt.get("payTo") == expected_pay_to

        age = now - int(receipt.get("issuedAt", 0))
        checks["fresh"] = -30 <= age <= self.max_age_seconds
        checks["nonce_unused"] = True if self.nonce_store is None else not self.nonce_store.seen(str(receipt.get("nonce")))

        for key, ok in checks.items():
            if not ok:
                return VerificationResult(False, f"failed check: {key}", checks)
        if self.nonce_store is not None:
            self.nonce_store.mark(str(receipt.get("nonce")))
        return VerificationResult(True, "ok", checks)

    def _signature_valid(self, receipt: dict, signature: str) -> bool:
        try:
            payload_b64, sig_hex = signature.split(".", 1)
        except ValueError:
            return False
        expected = hmac.new(self.shared_secret.encode(), payload_b64.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig_hex):
            return False
        try:
            decoded = json.loads(base64.b64decode(payload_b64).decode())
        except Exception:
            return False
        return decoded == json.loads(canonical(receipt))
