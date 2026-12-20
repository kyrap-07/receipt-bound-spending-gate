import json
import time
from pathlib import Path
from receipt_bound_gate import SpendingGate, PolicyConfig, SpendLedger, ApprovalStore, AuditLog, NonceStore, PaymentRequest, sign_receipt
from receipt_bound_gate.models import DecisionStatus


def make_gate(tmp_path, **policy_kwargs):
    policy = PolicyConfig(**policy_kwargs)
    gate = SpendingGate(
        policy=policy,
        ledger=SpendLedger(tmp_path / "ledger.jsonl"),
        audit=AuditLog(tmp_path / "audit.jsonl"),
        approvals=ApprovalStore(tmp_path / "approvals.json"),
        receipt_secret="test-secret",
        nonce_store=NonceStore(tmp_path / "used_nonces.txt"),
        now=1760000000,
    )
    return gate


def receipt_for(resource, amount, nonce="n1", issued_at=1760000000):
    return {
        "resource": resource,
        "amount": str(amount),
        "asset": "USDC",
        "network": "eip155:84532",
        "payTo": "0x1111111111111111111111111111111111111111",
        "nonce": nonce,
        "issuedAt": issued_at,
    }


def base_request(receipt, amount=3000):
    return PaymentRequest(
        agent_id="agent-1",
        resource="https://api.example.com/weather",
        amount=amount,
        asset="USDC",
        network="eip155:84532",
        pay_to="0x1111111111111111111111111111111111111111",
        reason="weather lookup",
        receipt=receipt,
        receipt_signature=sign_receipt(receipt, "test-secret"),
    )


def test_allows_valid_receipt_and_reserves(tmp_path):
    gate = make_gate(tmp_path)
    r = receipt_for("https://api.example.com/weather", 3000)
    d = gate.authorize(base_request(r))
    assert d.status == DecisionStatus.ALLOW, d.reason
    assert gate.ledger.total_reserved_plus_settled("agent-1", "USDC") == 3000
    assert gate.ledger.total_settled("agent-1", "USDC") == 0
    gate.settle(d.request_id)
    assert gate.ledger.total_settled("agent-1", "USDC") == 3000
    assert len(gate.audit.entries()) >= 2


def test_denies_receipt_bound_mismatch(tmp_path):
    gate = make_gate(tmp_path)
    r = receipt_for("https://api.example.com/other", 3000)
    d = gate.authorize(base_request(r))
    assert d.status == DecisionStatus.DENY
    assert "receipt rejected" in d.reason
    assert gate.ledger.entries() == []


def test_reservation_prevents_overspend(tmp_path):
    gate = make_gate(tmp_path, daily_limit=10000, auto_approve_up_to=10000)
    for i in range(3):
        r = receipt_for("https://api.example.com/weather", 4000, nonce=f"n{i}")
        d = gate.authorize(base_request(r, amount=4000))
        if i < 2:
            assert d.status == DecisionStatus.ALLOW, d.reason
        else:
            assert d.status == DecisionStatus.DENY
            assert "daily limit" in d.reason


def test_human_approval_flow(tmp_path):
    gate = make_gate(tmp_path, auto_approve_up_to=5000, daily_limit=50000)
    r = receipt_for("https://api.example.com/weather", 9000)
    d = gate.authorize(base_request(r, amount=9000))
    assert d.status == DecisionStatus.NEEDS_APPROVAL
    assert len(gate.approvals.pending()) == 1
    assert gate.ledger.entries() == []

    approved = gate.approve_and_reserve(d.request_id, "alice", "ok")
    assert approved.status == DecisionStatus.ALLOW
    assert gate.ledger.total_reserved_plus_settled("agent-1", "USDC") == 9000
    gate.settle(d.request_id)
    assert gate.ledger.total_settled("agent-1", "USDC") == 9000


def test_blocked_resource_and_cancel_releases_budget(tmp_path):
    gate = make_gate(tmp_path, blocked_resources=["https://api.example.com/admin"], daily_limit=10000, auto_approve_up_to=10000)
    r = receipt_for("https://api.example.com/admin/data", 2000)
    req = base_request(r, amount=2000)
    req.resource = "https://api.example.com/admin/data"
    d = gate.authorize(req)
    assert d.status == DecisionStatus.DENY
    assert "blocked resource" in d.reason

    r2 = receipt_for("https://api.example.com/weather", 6000, nonce="n2")
    d2 = gate.authorize(base_request(r2, amount=6000))
    assert d2.status == DecisionStatus.ALLOW
    assert gate.ledger.total_reserved_plus_settled("agent-1", "USDC") == 6000
    gate.cancel(d2.request_id)
    assert gate.ledger.total_reserved_plus_settled("agent-1", "USDC") == 0

    r3 = receipt_for("https://api.example.com/weather", 9000, nonce="n3")
    d3 = gate.authorize(base_request(r3, amount=9000))
    assert d3.status == DecisionStatus.ALLOW
