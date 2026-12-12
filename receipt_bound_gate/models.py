from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional


class DecisionStatus(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    NEEDS_APPROVAL = "NEEDS_APPROVAL"


@dataclass
class PaymentRequest:
    agent_id: str
    resource: str
    amount: int
    asset: str
    network: str
    pay_to: str
    reason: str = ""
    receipt: Optional[dict] = None
    receipt_signature: Optional[str] = None
    request_id: Optional[str] = None


@dataclass
class Decision:
    status: DecisionStatus
    reason: str
    request_id: str
    checks: dict = field(default_factory=dict)
    reservation_id: Optional[str] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        return d


@dataclass
class PolicyConfig:
    currency: str = "USDC"
    daily_limit: int = 50000
    per_request_limit: int = 15000
    auto_approve_up_to: int = 5000
    blocked_resources: list[str] = field(default_factory=list)
    allowed_networks: list[str] = field(default_factory=list)
    require_receipt: bool = True
    max_receipt_age_seconds: int = 300

    @classmethod
    def from_file(cls, path) -> "PolicyConfig":
        import json
        from pathlib import Path
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        allowed = set(cls.__dataclass_fields__.keys())
        return cls(**{k: v for k, v in data.items() if k in allowed})


@dataclass
class ReceiptEnvelope:
    receipt: dict
    signature: str
