from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Mapping

import yaml
from sqlalchemy import text
from sqlalchemy.orm import Session

from tradingbot.db.session import get_session

FLAGS_TO_COLUMNS = {
    "nlp": "nlp_classification_error",
    "nlp_classification_error": "nlp_classification_error",
    "reflex": "reflexivity_signal_error",
    "reflexivity": "reflexivity_signal_error",
    "reflexivity_signal_error": "reflexivity_signal_error",
}

REPORTS_ROOT = Path(__file__).resolve().parents[2] / "reports" / "reviews"


@dataclass(frozen=True)
class LearningFeedbackRecord:
    trade_id: str
    postmortem_notes: str | None
    nlp_classification_error: bool
    reflexivity_signal_error: bool
    symbol: str | None
    direction: str | None
    entry: float | None
    pnl: float | None


def _normalise_flags(flags: Mapping[str, object] | None) -> dict[str, bool]:
    resolved: dict[str, bool] = {
        "nlp_classification_error": False,
        "reflexivity_signal_error": False,
    }
    if not flags:
        return resolved
    for raw_key, raw_value in flags.items():
        column = FLAGS_TO_COLUMNS.get(raw_key.lower())
        if not column:
            continue
        resolved[column] = _to_bool(raw_value)
    return resolved


def _to_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "y"}:
            return True
        if lowered in {"0", "false", "no", "n"}:
            return False
    raise ValueError(f"Cannot coerce value to bool: {value!r}")


def log_postmortem(
    trade_id: str,
    notes: str,
    flags: Mapping[str, object] | None = None,
    *,
    session: Session | None = None,
) -> None:
    """
    Persist post-mortem analysis for the supplied trade.
    """
    if not trade_id:
        raise ValueError("trade_id is required")

    payload_flags = _normalise_flags(flags)

    ctx = session if session is not None else get_session()
    owns_session = session is None

    try:
        if owns_session:
            with ctx as managed_session:
                _log_postmortem_impl(managed_session, trade_id, notes, payload_flags)
        else:
            _log_postmortem_impl(ctx, trade_id, notes, payload_flags)  # type: ignore[arg-type]
    finally:
        if owns_session:
            return


def _log_postmortem_impl(
    session: Session,
    trade_id: str,
    notes: str,
    flags: Mapping[str, bool],
) -> None:
    trade_exists = session.execute(
        text("SELECT 1 FROM trades WHERE trade_id = :trade_id"),
        {"trade_id": trade_id},
    ).scalar()

    if not trade_exists:
        raise ValueError(f"Trade {trade_id!r} does not exist")

    stmt = text(
        """
        INSERT INTO learning_feedback (
            trade_id,
            postmortem_notes,
            nlp_classification_error,
            reflexivity_signal_error,
            reviewed_date
        ) VALUES (
            :trade_id,
            :notes,
            :nlp_classification_error,
            :reflexivity_signal_error,
            NULL
        )
        ON CONFLICT (trade_id)
        DO UPDATE SET
            postmortem_notes = excluded.postmortem_notes,
            nlp_classification_error = excluded.nlp_classification_error,
            reflexivity_signal_error = excluded.reflexivity_signal_error,
            reviewed_date = NULL
        """
    )
    params = {
        "trade_id": trade_id,
        "notes": notes,
        **flags,
    }
    session.execute(stmt, params)


def monthly_review(
    *,
    as_of: date | None = None,
    session: Session | None = None,
) -> Path | None:
    """
    Aggregate unresolved feedback entries and emit a YAML report.

    Returns the path to the generated YAML file, or ``None`` when there are no
    outstanding records.
    """
    ctx = session if session is not None else get_session()
    owns_session = session is None

    try:
        if owns_session:
            with ctx as managed_session:
                return _monthly_review_impl(managed_session, as_of=as_of)
        return _monthly_review_impl(ctx, as_of=as_of)  # type: ignore[arg-type]
    finally:
        if owns_session:
            return None


def _monthly_review_impl(session: Session, *, as_of: date | None) -> Path | None:
    reference_date = as_of or date.today()
    rows = session.execute(
        text(
            """
            SELECT
                lf.trade_id,
                lf.postmortem_notes,
                COALESCE(lf.nlp_classification_error, 0) AS nlp_classification_error,
                COALESCE(lf.reflexivity_signal_error, 0) AS reflexivity_signal_error,
                t.symbol,
                t.direction,
                t.entry,
                t.pnl
            FROM learning_feedback AS lf
            JOIN trades AS t ON t.trade_id = lf.trade_id
            WHERE lf.reviewed_date IS NULL
            """
        )
    ).mappings()

    feedback_records = [
        LearningFeedbackRecord(
            trade_id=row["trade_id"],
            postmortem_notes=row["postmortem_notes"],
            nlp_classification_error=bool(row["nlp_classification_error"]),
            reflexivity_signal_error=bool(row["reflexivity_signal_error"]),
            symbol=row["symbol"],
            direction=row["direction"],
            entry=row["entry"],
            pnl=row["pnl"],
        )
        for row in rows
    ]

    if not feedback_records:
        return None

    aggregates = defaultdict(list)
    for record in feedback_records:
        if record.nlp_classification_error:
            aggregates["nlp_classification_error"].append(record)
        if record.reflexivity_signal_error:
            aggregates["reflexivity_signal_error"].append(record)

    if not aggregates:
        return None

    REPORTS_ROOT.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    report_path = REPORTS_ROOT / f"{reference_date:%Y-%m}-postmortem-{timestamp}.yaml"

    proposals = []
    for flag_name, records in sorted(aggregates.items(), key=lambda item: item[0]):
        proposals.append(
            {
                "flag": flag_name,
                "occurrences": len(records),
                "trade_ids": [record.trade_id for record in records],
                "symbols": sorted({record.symbol for record in records if record.symbol}),
                "note_snippets": [
                    (record.postmortem_notes or "")[:240] for record in records[:5]
                ],
                "pnl_summary": {
                    "min": min((record.pnl for record in records if record.pnl is not None), default=None),
                    "max": max((record.pnl for record in records if record.pnl is not None), default=None),
                    "avg": _safe_average([record.pnl for record in records if record.pnl is not None]),
                },
            }
        )

    payload = {
        "generated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "as_of_month": f"{reference_date:%Y-%m}",
        "total_trades_reviewed": len(feedback_records),
        "proposals": proposals,
    }

    report_path.write_text(
        yaml.safe_dump(payload, sort_keys=False),
        encoding="utf-8",
    )

    today = reference_date
    for record in feedback_records:
        session.execute(
            text(
                """
                UPDATE learning_feedback
                SET reviewed_date = :reviewed_date
                WHERE trade_id = :trade_id
                """
            ),
            {
                "reviewed_date": today,
                "trade_id": record.trade_id,
            },
        )

    return report_path


def _safe_average(values: Iterable[float | None]) -> float | None:
    filtered = [value for value in values if value is not None]
    if not filtered:
        return None
    return sum(filtered) / len(filtered)


