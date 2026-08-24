"""Persistent audit logging for paper-trade signals and decisions."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loguru import logger


class PaperTradeLogger:
    """Append-only JSONL logger for signal and execution audit events."""

    def __init__(self, audit_dir: str = "artifacts/paper_trading"):
        self.audit_dir = Path(audit_dir)
        self.audit_dir.mkdir(parents=True, exist_ok=True)

    def log_event(self, event_type: str, payload: dict[str, Any]) -> None:
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            **payload,
        }
        event_date = datetime.now(timezone.utc).strftime("%Y%m%d")
        output_path = self.audit_dir / f"paper_trade_audit_{event_date}.jsonl"

        try:
            with output_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, ensure_ascii=True) + "\n")
        except Exception as exc:
            logger.error(f"Failed to write paper-trade audit event: {exc}")