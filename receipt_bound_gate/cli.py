from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .models import PaymentRequest, PolicyConfig
from .gate import SpendingGate
from .ledger import SpendLedger
from .approvals import ApprovalStore
from .audit import AuditLog
from .receipts import NonceStore, sign_receipt


def build_gate(state: Path) -> SpendingGate:
    policy_path = state / "policy.json"
    if not policy_path.exists():
        policy = PolicyConfig()
        state.mkdir(parents=True, exist_ok=True)
        policy_path.write_text(json.dumps(policy.__dict__, indent=2), encoding="utf-8")
    else:
        policy = PolicyConfig.from_file(policy_path)
    return SpendingGate(
        policy=policy,
        ledger=SpendLedger(state / "ledger.jsonl"),
        audit=AuditLog(state / "audit.jsonl"),
        approvals=ApprovalStore(state / "approvals.json"),
        receipt_secret=os.environ.get("GATE_RECEIPT_SECRET", "dev-demo-secret"),
        nonce_store=NonceStore(state / "used_nonces.txt"),
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="receipt-bound-spending-gate")
    p.add_argument("--state", default="./state")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="Create state files and default policy")

    a = sub.add_parser("authorize", help="Evaluate a payment request")
    a.add_argument("--agent", required=True)
    a.add_argument("--resource", required=True)
    a.add_argument("--amount", required=True, type=int)
    a.add_argument("--asset", required=True)
    a.add_argument("--network", required=True)
    a.add_argument("--pay-to", required=True)
    a.add_argument("--reason", default="")
    a.add_argument("--receipt", help="Path to receipt JSON")
    a.add_argument("--signature-file", help="Path to signature string")

    ap = sub.add_parser("approve", help="Approve a pending request and reserve budget")
    ap.add_argument("--request-id", required=True)
    ap.add_argument("--reviewer", required=True)
    ap.add_argument("--note", default="")

    rej = sub.add_parser("reject", help="Reject a pending request")
    rej.add_argument("--request-id", required=True)
    rej.add_argument("--reviewer", required=True)
    rej.add_argument("--note", default="")

    s = sub.add_parser("settle", help="Mark a reserved payment as settled")
    s.add_argument("--request-id", required=True)

    c = sub.add_parser("cancel", help="Cancel a reservation and release budget")
    c.add_argument("--request-id", required=True)

    sub.add_parser("pending", help="List pending approvals")
    sub.add_parser("audit", help="Print audit log")
    sub.add_parser("ledger", help="Print ledger entries")

    sg = sub.add_parser("sign-receipt", help="Sign a receipt JSON for local demos")
    sg.add_argument("--receipt", required=True)

    args = p.parse_args(argv)
    state = Path(args.state)
    gate = build_gate(state)

    if args.cmd == "init":
        state.mkdir(parents=True, exist_ok=True)
        if not (state / "policy.json").exists():
            (state / "policy.json").write_text(json.dumps(PolicyConfig().__dict__, indent=2), encoding="utf-8")
        print(f"initialized state in {state.resolve()}")
        return 0

    if args.cmd == "authorize":
        receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8")) if args.receipt else None
        signature = Path(args.signature_file).read_text(encoding="utf-8").strip() if args.signature_file else None
        req = PaymentRequest(
            agent_id=args.agent, resource=args.resource, amount=args.amount,
            asset=args.asset, network=args.network, pay_to=args.pay_to,
            reason=args.reason, receipt=receipt, receipt_signature=signature,
        )
        decision = gate.authorize(req)
        print(json.dumps(decision.to_dict(), indent=2))
        return 0 if decision.status.value == "ALLOW" else 2

    if args.cmd == "approve":
        decision = gate.approve_and_reserve(args.request_id, args.reviewer, args.note)
        print(json.dumps(decision.to_dict(), indent=2))
        return 0

    if args.cmd == "reject":
        entry = gate.approvals.mark_rejected(args.request_id, args.reviewer, args.note)
        gate.audit.record(event="rejection", request_id=args.request_id, reviewer=args.reviewer, note=args.note)
        print(json.dumps(entry, indent=2))
        return 0

    if args.cmd == "settle":
        print(json.dumps(gate.settle(args.request_id), indent=2))
        return 0

    if args.cmd == "cancel":
        print(json.dumps(gate.cancel(args.request_id), indent=2))
        return 0

    if args.cmd == "pending":
        print(json.dumps(gate.approvals.pending(), indent=2))
        return 0

    if args.cmd == "audit":
        for e in gate.audit.entries():
            print(json.dumps(e, ensure_ascii=False, default=str))
        return 0

    if args.cmd == "ledger":
        for e in gate.ledger.entries():
            print(json.dumps(e, ensure_ascii=False))
        return 0

    if args.cmd == "sign-receipt":
        receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
        print(sign_receipt(receipt, os.environ.get("GATE_RECEIPT_SECRET", "dev-demo-secret")))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
