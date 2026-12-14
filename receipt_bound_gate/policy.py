from __future__ import annotations

from .models import DecisionStatus, PaymentRequest, PolicyConfig
from .ledger import SpendLedger


def evaluate_policy(request: PaymentRequest, policy: PolicyConfig, ledger: SpendLedger):
    checks = {}

    if request.asset != policy.currency:
        return _result(DecisionStatus.DENY, f"asset not allowed: {request.asset}", {"currency_match": False})

    checks["currency_match"] = True

    if policy.allowed_networks and request.network not in policy.allowed_networks:
        return _result(DecisionStatus.DENY, f"network not allowed: {request.network}", {**checks, "network_allowed": False})
    checks["network_allowed"] = True

    if any(request.resource.startswith(b) for b in policy.blocked_resources):
        return _result(DecisionStatus.DENY, "blocked resource", {**checks, "resource_allowed": False})
    checks["resource_allowed"] = True

    if request.amount > policy.per_request_limit:
        return _result(DecisionStatus.DENY, "exceeds per-request limit", {**checks, "per_request_limit": False})
    checks["per_request_limit"] = True

    spent = ledger.total_reserved_plus_settled(request.agent_id, request.asset)
    if spent + request.amount > policy.daily_limit:
        return _result(DecisionStatus.DENY, "exceeds daily limit (including reservations)", {**checks, "daily_limit": False})
    checks["daily_limit"] = True

    if request.amount > policy.auto_approve_up_to:
        return _result(DecisionStatus.NEEDS_APPROVAL, "requires human approval", {**checks, "auto_approve": False})
    checks["auto_approve"] = True

    return _result(DecisionStatus.ALLOW, "policy passed", checks)


class _PolicyResult:
    def __init__(self, status, reason, checks):
        self.status = status
        self.reason = reason
        self.checks = checks


def _result(status, reason, checks):
    return _PolicyResult(status, reason, checks)
