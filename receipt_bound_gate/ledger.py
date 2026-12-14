from __future__ import annotations

from pathlib import Path
import json
import threading


class SpendLedger:
    """File-backed ledger with reservations.

    Reservation flow:
      reserve() -> status 'reserved'
      settle()  -> status 'settled' (spend counted once)
      cancel()  -> status 'cancelled' (budget released)
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch()
        self._lock = threading.Lock()

    def _read(self) -> list[dict]:
        with self.path.open("r", encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def _append(self, entry: dict) -> dict:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def reserve(self, *, request_id: str, agent_id: str, resource: str, amount: int,
                asset: str, network: str, reason: str = "") -> str:
        with self._lock:
            entries = self._read()
            if any(e.get("request_id") == request_id for e in entries):
                raise ValueError(f"duplicate request_id: {request_id}")
            entry = {
                "request_id": request_id,
                "agent_id": agent_id,
                "resource": resource,
                "amount": int(amount),
                "asset": asset,
                "network": network,
                "reason": reason,
                "status": "reserved",
                "ts": int(__import__("time").time()),
            }
            return self._append(entry)["request_id"]

    def total_reserved_plus_settled(self, agent_id: str, asset: str) -> int:
        total = 0
        for e in self._read():
            if e.get("agent_id") != agent_id or e.get("asset") != asset:
                continue
            if e.get("status") in ("reserved", "settled"):
                total += int(e.get("amount", 0))
        return total

    def total_settled(self, agent_id: str, asset: str) -> int:
        return sum(int(e.get("amount", 0)) for e in self._read()
                   if e.get("agent_id") == agent_id and e.get("asset") == asset and e.get("status") == "settled")

    def _transition(self, request_id: str, expected: str, new: str) -> dict:
        with self._lock:
            entries = self._read()
            for e in entries:
                if e.get("request_id") == request_id:
                    if e.get("status") != expected:
                        raise ValueError(f"cannot {new}: status is {e.get('status')}, expected {expected}")
                    e["status"] = new
                    with self.path.open("w", encoding="utf-8") as f:
                        for row in entries:
                            f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    return e
            raise ValueError(f"request not found: {request_id}")

    def settle(self, request_id: str) -> dict:
        return self._transition(request_id, "reserved", "settled")

    def cancel(self, request_id: str) -> dict:
        return self._transition(request_id, "reserved", "cancelled")

    def entries(self) -> list[dict]:
        return self._read()
