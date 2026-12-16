from __future__ import annotations

from pathlib import Path
import json
import threading
import time


class ApprovalStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("{}", encoding="utf-8")
        self._lock = threading.Lock()

    def _read(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8") or "{}")

    def _write(self, data: dict) -> None:
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def queue(self, *, request_id: str, request, reason: str) -> dict:
        with self._lock:
            data = self._read()
            if request_id in data:
                return data[request_id]
            from dataclasses import asdict
            entry = {
                "request_id": request_id,
                "status": "pending",
                "reason": reason,
                "created_at": int(time.time()),
                "request": asdict(request),
                "reviewer": None,
                "note": "",
            }
            data[request_id] = entry
            self._write(data)
            return entry

    def get(self, request_id: str):
        return self._read().get(request_id)

    def mark_approved(self, request_id: str, reviewer: str, note: str = "") -> dict:
        with self._lock:
            data = self._read()
            if request_id not in data:
                raise ValueError(f"pending request not found: {request_id}")
            if data[request_id]["status"] != "pending":
                raise ValueError(f"request already {data[request_id]['status']}")
            data[request_id]["status"] = "approved"
            data[request_id]["reviewer"] = reviewer
            data[request_id]["note"] = note
            data[request_id]["approved_at"] = int(time.time())
            self._write(data)
            return data[request_id]

    def mark_rejected(self, request_id: str, reviewer: str, note: str = "") -> dict:
        with self._lock:
            data = self._read()
            if request_id not in data:
                raise ValueError(f"pending request not found: {request_id}")
            data[request_id]["status"] = "rejected"
            data[request_id]["reviewer"] = reviewer
            data[request_id]["note"] = note
            self._write(data)
            return data[request_id]

    def pending(self) -> list[dict]:
        return [e for e in self._read().values() if e.get("status") == "pending"]
