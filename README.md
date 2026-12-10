# Receipt-Bound Spending Gate

[![tests](https://github.com/kyrap-07/receipt-bound-spending-gate/actions/workflows/tests.yml/badge.svg)](https://github.com/kyrap-07/receipt-bound-spending-gate/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

A secure payment authorization layer for AI agents that use x402-style payment flows.

> Built as the final project in a 3-month learning series on agent payments. The earlier repos are linked at the bottom.

It sits in front of agent spend actions and answers one question: **"Is this payment allowed right now?"**

Before an agent pays for a tool/API call, the gate:

- verifies a signed payment receipt is bound to the request
- enforces spending policies (per-request cap, daily budget, allow/deny rules)
- prevents overspending with transaction reservations
- supports human approval for restricted/high-risk payments
- writes an auditable decision log

## Why this exists

Once an agent can spend money, "call API, pay 402, retry" is not enough. Real systems need controls:

- a receipt might be replayed or used for the wrong resource
- retries can accidentally double-spend
- an agent can burn through a budget faster than expected
- some actions should require a human

This project combines those checks into one small gate.

## Core concepts

- **Receipt-bound**: a payment is only accepted if its signed receipt matches the resource/amount/asset/network/payee context.
- **Spending gate**: policy decides llow, deny, or 
eeds_approval.
- **Reservation**: budget is reserved before execution to avoid race/double-spend.
- **Audit log**: every decision is recorded as JSONL for review.

## Project layout

`	ext
receipt_bound_gate/
  gate.py          # main decision engine
  receipts.py      # receipt verification (HMAC demo)
  policy.py        # spending policy rules
  ledger.py        # budget + reservations + settlement
  approvals.py     # human approval queue (file-based)
  audit.py         # JSONL audit log
  cli.py           # command line interface
  models.py        # dataclasses/types
examples/
  demo_flow.py
  sample_receipt.json
tests/
`

## Quick start

`ash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q
`

## CLI demo

Initialize state files:

`ash
python -m receipt_bound_gate init --state ./state
`

Check a payment request (dry decision):

`ash
python -m receipt_bound_gate authorize \
  --state ./state \
  --agent agent-1 \
  --resource https://api.example.com/weather \
  --amount 10000 \
  --asset USDC \
  --network eip155:84532 \
  --pay-to 0x1111111111111111111111111111111111111111 \
  --reason "weather lookup" \
  --receipt examples/sample_receipt.json \
  --signature-file examples/sample_receipt.sig
`

Approve a pending request:

`ash
python -m receipt_bound_gate approve --state ./state --request-id <id> --reviewer alice --note "ok"
`

Settle a reserved payment:

`ash
python -m receipt_bound_gate settle --state ./state --request-id <id>
`

## Policy example (policy.json)

`json
{
  "currency": "USDC",
  "daily_limit": 50000,
  "per_request_limit": 15000,
  "auto_approve_up_to": 5000,
  "blocked_resources": ["https://api.example.com/expensive-admin"],
  "allowed_networks": ["eip155:84532"],
  "require_receipt": true
}
`

## How a decision is made

```mermaid
flowchart LR
    A[Agent payment request] --> B{Valid fields?}
    B -->|no| DENY[DENY + audit]
    B -->|yes| C[Verify signed receipt\nresource/amount/asset/network/payTo/expiry/nonce]
    C -->|invalid| DENY
    C -->|valid| E[Evaluate spending policy]
    E -->|blocked| DENY
    E -->|above approval threshold| PENDING[NEEDS_APPROVAL\nqueue for human]
    PENDING -->|approved| RESERVE
    E -->|allowed| RESERVE[Reserve budget]
    RESERVE --> ALLOW[ALLOW + audit]
    ALLOW --> SETTLE[Settle / cancel reservation]
    SETTLE --> AUDIT[Audit log]
```

1. Validate request fields.
2. Verify receipt signature + binding (resource/amount/asset/network/payTo/expiry/nonce).
3. Evaluate policy rules.
4. If allowed, reserve budget.
5. Emit audit event.
6. Return ALLOW, DENY, or NEEDS_APPROVAL.

## Security / safety notes

- This demo uses **HMAC signatures** to keep the project runnable locally. Real x402 integrations should use scheme-specific cryptographic verification (e.g. wallet signatures / facilitator verification).
- Nonce replay protection is local-file based in this demo.
- Reservations prevent budget overrun in a single-process flow; distributed deployments need a shared DB/transactional store.
- Audit logs are append-only JSONL for traceability.

## Limitations

- No real blockchain settlement.
- No real Coinbase facilitator call (policy/receipt gate only).
- File-based state is for demos and small local runs.

## Roadmap

- [ ] SQLite/Postgres-backed state store
- [ ] real x402 verifier adapter interface
- [ ] per-agent policies and rate limits
- [ ] signed audit trail
- [ ] web dashboard for approvals

## Related projects in this series

- x402-hello-paid-api - basic x402 402/payment handshake
- x402-client-playground - mock pay-and-retry client
- gent-spend-ledger - simple spend tracking
- x402-receipt-verifier - receipt verification primitive

## License

MIT

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for release notes.
