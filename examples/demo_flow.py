"""End-to-end demo of the receipt-bound spending gate.

Run with:
    GATE_RECEIPT_SECRET=test-secret python examples/demo_flow.py
"""
from pathlib import Path
import shutil
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from receipt_bound_gate import (
    ApprovalStore, AuditLog, NonceStore, PaymentRequest, PolicyConfig,
    SpendLedger, SpendingGate, sign_receipt,
)
from receipt_bound_gate.models import DecisionStatus

SECRET = "test-secret"
NOW = int(time.time())
PAY_TO = "0x1111111111111111111111111111111111111111"
RESOURCE = "https://api.example.com/weather"


def receipt(amount: int, nonce: str):
    return {
        "resource": RESOURCE,
        "amount": str(amount),
        "asset": "USDC",
        "network": "eip155:84532",
        "payTo": PAY_TO,
        "nonce": nonce,
        "issuedAt": NOW,
    }


def main():
    tmp = Path(tempfile.mkdtemp(prefix="rbsg-demo-"))
    try:
        gate = SpendingGate(
            policy=PolicyConfig(
                daily_limit=20000,
                per_request_limit=15000,
                auto_approve_up_to=5000,
            ),
            ledger=SpendLedger(tmp / "ledger.jsonl"),
            audit=AuditLog(tmp / "audit.jsonl"),
            approvals=ApprovalStore(tmp / "approvals.json"),
            receipt_secret=SECRET,
            nonce_store=NonceStore(tmp / "used_nonces.txt"),
            now=NOW,
        )

        def request(amount, nonce):
            r = receipt(amount, nonce)
            return PaymentRequest(
                agent_id="agent-1",
                resource=RESOURCE,
                amount=amount,
                asset="USDC",
                network="eip155:84532",
                pay_to=PAY_TO,
                reason="weather lookup for user query",
                receipt=r,
                receipt_signature=sign_receipt(r, SECRET),
            )

        print("1) small payment with valid receipt -> ALLOW")
        d1 = gate.authorize(request(3000, "nonce-1"))
        print("  ", d1.status.value, "-", d1.reason)
        gate.settle(d1.request_id)

        print("\n2) same receipt replayed -> DENY")
        d2 = gate.authorize(PaymentRequest(
            agent_id="agent-1", resource=RESOURCE, amount=3000, asset="USDC",
            network="eip155:84532", pay_to=PAY_TO,
            receipt=receipt(3000, "nonce-1"),
            receipt_signature=sign_receipt(receipt(3000, "nonce-1"), SECRET),
        ))
        print("  ", d2.status.value, "-", d2.reason)

        print("\n3) larger payment -> NEEDS_APPROVAL")
        d3 = gate.authorize(request(9000, "nonce-2"))
        print("  ", d3.status.value, "-", d3.reason)
        approved = gate.approve_and_reserve(d3.request_id, reviewer="alice", note="ok to proceed")
        print("  ", approved.status.value, "-", approved.reason)
        gate.settle(d3.request_id)

        print("\n4) another payment that exceeds daily limit -> DENY")
        d4 = gate.authorize(request(9000, "nonce-3"))
        print("  ", d4.status.value, "-", d4.reason)

        print("\nfinal settled spend:", gate.ledger.total_settled("agent-1", "USDC"), "units")
        print("audit events:", len(gate.audit.entries()))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
