"""Summarize paper-trade audit logs written as JSONL events."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Summarize paper-trading audit JSONL files."
    )
    parser.add_argument(
        "--audit-path",
        default="artifacts/paper_trading",
        help="Audit directory or a single paper_trade_audit_YYYYMMDD.jsonl file.",
    )
    parser.add_argument(
        "--date",
        help="Optional UTC date filter in YYYYMMDD format when reading a directory.",
    )
    return parser.parse_args()


def _resolve_input_files(audit_path: Path, date_filter: str | None) -> list[Path]:
    if audit_path.is_file():
        return [audit_path]

    if not audit_path.exists():
        raise FileNotFoundError(f"Audit path not found: {audit_path}")

    if date_filter:
        candidate = audit_path / f"paper_trade_audit_{date_filter}.jsonl"
        if candidate.exists():
            return [candidate]
        raise FileNotFoundError(f"Audit file not found for date {date_filter}: {candidate}")

    return sorted(audit_path.glob("paper_trade_audit_*.jsonl"))


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _load_events(files: list[Path]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []

    for file_path in files:
        with file_path.open("r", encoding="utf-8") as handle:
            for line_number, raw_line in enumerate(handle, start=1):
                line = raw_line.strip()
                if not line:
                    continue

                try:
                    payload = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid JSON in {file_path} at line {line_number}: {exc}"
                    ) from exc

                payload["_source_file"] = str(file_path)
                events.append(payload)

    return events


def _format_float(value: float | None, precision: int = 4) -> str:
    if value is None:
        return "n/a"
    return f"{value:.{precision}f}"


def _print_summary(files: list[Path], events: list[dict[str, Any]]) -> None:
    print("PAPER TRADE AUDIT SUMMARY")
    print(f"Files analyzed: {len(files)}")
    print(f"Events loaded: {len(events)}")

    if not events:
        return

    timestamps = [event.get("timestamp") for event in events if event.get("timestamp")]
    timestamps_sorted = sorted(timestamps)
    if timestamps_sorted:
        print(f"Time range (UTC): {timestamps_sorted[0]} -> {timestamps_sorted[-1]}")

    event_counts = Counter(str(event.get("event_type", "unknown")) for event in events)
    print("\nEvent counts:")
    for event_type, count in event_counts.most_common():
        print(f"  {event_type}: {count}")

    signal_events = [event for event in events if event.get("event_type") == "signal_generated"]
    if signal_events:
        signal_counts = Counter(_safe_int(event.get("signal")) for event in signal_events)
        signal_confidences = [
            confidence
            for event in signal_events
            if (confidence := _safe_float(event.get("confidence"))) is not None
        ]
        signal_sources = Counter(str(event.get("signal_source", "unknown")) for event in signal_events)

        print("\nSignal generation:")
        print(f"  buy_signals: {signal_counts.get(1, 0)}")
        print(f"  sell_signals: {signal_counts.get(-1, 0)}")
        print(f"  neutral_signals: {signal_counts.get(0, 0)}")
        print(f"  avg_confidence: {_format_float(mean(signal_confidences) if signal_confidences else None, 6)}")
        print(f"  max_confidence: {_format_float(max(signal_confidences) if signal_confidences else None, 6)}")
        print(f"  min_confidence: {_format_float(min(signal_confidences) if signal_confidences else None, 6)}")
        print(f"  sources: {dict(signal_sources)}")

    skipped_events = [event for event in events if event.get("event_type") in {"signal_skipped", "order_skipped"}]
    if skipped_events:
        skip_reasons = Counter(str(event.get("reason", "unknown")) for event in skipped_events)
        print("\nSkip reasons:")
        for reason, count in skip_reasons.most_common():
            print(f"  {reason}: {count}")

    order_events = [event for event in events if event.get("event_type") == "order_placed"]
    if order_events:
        order_sides = Counter(str(event.get("side", "unknown")) for event in order_events)
        order_quantities = [
            quantity
            for event in order_events
            if (quantity := _safe_float(event.get("quantity"))) is not None
        ]
        order_risk = [
            risk_amount
            for event in order_events
            if (risk_amount := _safe_float(event.get("risk_amount"))) is not None
        ]
        print("\nOrders placed:")
        print(f"  total: {len(order_events)}")
        print(f"  sides: {dict(order_sides)}")
        print(f"  avg_quantity: {_format_float(mean(order_quantities) if order_quantities else None, 6)}")
        print(f"  avg_risk_amount: {_format_float(mean(order_risk) if order_risk else None, 6)}")

    error_events = [event for event in events if str(event.get("event_type", "")).endswith("_error")]
    if error_events:
        error_counts = Counter(str(event.get("event_type", "unknown")) for event in error_events)
        print("\nErrors:")
        for error_type, count in error_counts.most_common():
            print(f"  {error_type}: {count}")

    symbol_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "events": 0,
            "signals": 0,
            "orders": 0,
            "skips": 0,
            "errors": 0,
            "confidences": [],
        }
    )

    for event in events:
        symbol = str(event.get("symbol") or "unknown")
        stats = symbol_stats[symbol]
        stats["events"] += 1

        event_type = str(event.get("event_type", "unknown"))
        if event_type == "signal_generated":
            stats["signals"] += 1
            confidence = _safe_float(event.get("confidence"))
            if confidence is not None:
                stats["confidences"].append(confidence)
        elif event_type == "order_placed":
            stats["orders"] += 1
        elif event_type.endswith("_skipped"):
            stats["skips"] += 1
        elif event_type.endswith("_error"):
            stats["errors"] += 1

    print("\nPer-symbol summary:")
    for symbol, stats in sorted(symbol_stats.items()):
        avg_confidence = (
            mean(stats["confidences"]) if stats["confidences"] else None
        )
        print(
            "  "
            f"{symbol}: events={stats['events']}, "
            f"signals={stats['signals']}, "
            f"orders={stats['orders']}, "
            f"skips={stats['skips']}, "
            f"errors={stats['errors']}, "
            f"avg_confidence={_format_float(avg_confidence, 6)}"
        )


def main() -> None:
    args = _parse_args()
    audit_path = Path(args.audit_path)
    files = _resolve_input_files(audit_path, args.date)
    events = _load_events(files)
    _print_summary(files, events)


if __name__ == "__main__":
    main()