# Changelog

All notable changes to this project are documented here.

## [0.1.0] - 2026-12-20

### Added
- Receipt-bound authorization gate with signed receipt checks, pricing/resource/asset/network/payee binding, expiry, and nonce replay protection
- Spending policies: per-request cap, daily limit including reservations, asset/network allowlists, blocked resources, human approval threshold
- Transaction reservations (`reserve` / `settle` / `cancel`) to prevent double-spend
- File-based approval queue and append-only JSONL decision audit log
- CLI and end-to-end demo script
- Test suite and CI workflow
