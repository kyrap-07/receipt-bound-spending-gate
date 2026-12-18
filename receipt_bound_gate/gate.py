from __future__ import annotations

from .models import Decision, DecisionStatus, PaymentRequest, PolicyConfig, ReceiptEnvelope
from .receipts import NonceStore, ReceiptVerifier
from .ledger import SpendLedger
from .approvals import ApprovalStore
from .audit import AuditLog
import uuid
import time


class SpendingGate:
    def __init__(self, *, policy: PolicyConfig, ledger: SpendLedger, audit: AuditLog, approvals: ApprovalStore,
                 receipt_secret: str, nonce_store: NonceStore | None = None, now=None):
        self.policy = policy
        self.ledger = ledger
        self.audit = audit
        self.approvals = approvals
        self.nonce_store = nonce_store
        self.receipt_verifier = ReceiptVerifier(
            shared_secret=receipt_secret,
            max_age_seconds=policy.max_receipt_age_seconds,
            nonce_store=nonce_store,
        )
        self._now = now

    def _timestamp(self) -> int:
        return int(time.time()) if self._now is None else int(self._now)

    def authorize(self, request: PaymentRequest) -> Decision:
        request_id = request.request_id or str(uuid.uuid4())
        checks = {}

        # 1. basic validation
        checks["fields_valid"] = bool(request.agent_id and request.resource and request.amount > 0 and request.asset and request.network and request.pay_to)
        if not checks["fields_valid"]:
            return self._deny(request_id, request, "invalid request fields", checks)

        # 2. receipt verification
        if self.policy.require_receipt:
            if not request.receipt or not request.receipt_signature:
                return self._deny(request_id, request, "missing receipt", {**checks, "receipt_bound": False})
            result = self.receipt_verifier.verify(
                receipt=request.receipt,
                signature=request.receipt_signature,
                expected_resource=request.resource,
                expected_amount=request.amount,
                expected_asset=request.asset,
                expected_network=request.network,
                expected_pay_to=request.pay_to,
                now=self._timestamp(),
            )
            checks["receipt_bound"] = result.ok
            if not result.ok:
                return self._deny(request_id, request, f"receipt rejected: {result.reason}", checks)
        else:
            checks["receipt_bound"] = True

        # 3. policy evaluation
        from .policy import evaluate_policy
        policy_result = evaluate_policy(request, self.policy, self.ledger)
        checks.update(policy_result.checks)

        if policy_result.status == DecisionStatus.DENY:
            return self._deny(request_id, request, policy_result.reason, checks)

        if policy_result.status == DecisionStatus.NEEDS_APPROVAL:
            self.approvals.queue(request_id=request_id, request=request, reason=policy_result.reason)
            decision = Decision(DecisionStatus.NEEDS_APPROVAL, policy_result.reason, request_id, checks)
            self.audit.record(event="decision", request_id=request_id, agent_id=request.agent_id, decision=decision.to_dict(), request=self._safe_request(request))
            return decision

        # 4. reserve budget
        try:
            reservation_id = self.ledger.reserve(
                request_id=request_id,
                agent_id=request.agent_id,
                resource=request.resource,
                amount=request.amount,
                asset=request.asset,
                network=request.network,
                reason=request.reason,
            )
        except ValueError as e:
            return self._deny(request_id, request, str(e), {**checks, "reservation": False})

        checks["reservation"] = True
        decision = Decision(DecisionStatus.ALLOW, "allowed and budget reserved", request_id, checks, reservation_id)
        self.audit.record(event="decision", request_id=request_id, agent_id=request.agent_id, decision=decision.to_dict(), request=self._safe_request(request))
        return decision

    def _deny(self, request_id: str, request: PaymentRequest, reason: str, checks: dict) -> Decision:
        decision = Decision(DecisionStatus.DENY, reason, request_id, checks)
        self.audit.record(event="decision", request_id=request_id, agent_id=request.agent_id, decision=decision.to_dict(), request=self._safe_request(request))
        return decision

    @staticmethod
    def _safe_request(request: PaymentRequest) -> dict:
        return {
            "agent_id": request.agent_id,
            "resource": request.resource,
            "amount": request.amount,
            "asset": request.asset,
            "network": request.network,
            "pay_to": request.pay_to,
            "reason": request.reason,
        }

    def approve_and_reserve(self, request_id: str, reviewer: str, note: str = "") -> Decision:
        entry = self.approvals.get(request_id)
        if entry is None:
            raise ValueError(f"pending request not found: {request_id}")
        req = PaymentRequest(**entry["request"])
        self.approvals.mark_approved(request_id, reviewer, note)
        reservation_id = self.ledger.reserve(
            request_id=request_id,
            agent_id=req.agent_id,
            resource=req.resource,
            amount=req.amount,
            asset=req.asset,
            network=req.network,
            reason=req.reason,
        )
        decision = Decision(DecisionStatus.ALLOW, f"approved by {reviewer}", request_id, {"human_approval": True, "reservation": True}, reservation_id)
        self.audit.record(event="approval", request_id=request_id, agent_id=req.agent_id, reviewer=reviewer, note=note, decision=decision.to_dict())
        return decision

    def settle(self, request_id: str) -> dict:
        entry = self.ledger.settle(request_id)
        self.audit.record(event="settlement", request_id=request_id, entry=entry)
        return entry

    def cancel(self, request_id: str) -> dict:
        entry = self.ledger.cancel(request_id)
        self.audit.record(event="cancellation", request_id=request_id, entry=entry)
        return entry
