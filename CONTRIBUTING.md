# Contributing

Contributions are welcome — especially anything around verification safety, policy design, or storage backends.

## Local setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q
python examples/demo_flow.py
```

## Guidelines

- Open an issue before changing the authorization flow.
- Add tests for new policy rules or receipt checks.
- Never commit real wallet keys or API secrets.
- Keep the demo HMAC verification clearly separated from any real facilitator integration.

## Good first issues

- SQLite-backed `NonceStore`
- per-agent policy overrides
- signed audit trail
