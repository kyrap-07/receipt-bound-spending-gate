# Security Policy

## Scope

This is a reference/demo implementation of an authorization gate for x402-style payment flows. The default receipt signature scheme is HMAC for local testing — **do not use the default secret in production**.

## Reporting a vulnerability

Please open a private security advisory on GitHub rather than a public issue. Include:

- what check is bypassed or weakened
- reproduction steps
- suggested fix (if you have one)

I'll try to respond within a few days.

## Production notes

Before using any part of this in a real payment flow:

- replace HMAC receipt verification with real scheme-specific cryptographic verification / facilitator verification
- use a shared transactional store for nonces, policies, and reservations
- secure the audit log (append-only, ideally signed)
- keep human approval authenticated and separated from the agent
