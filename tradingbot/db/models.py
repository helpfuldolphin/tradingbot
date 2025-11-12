from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    JSON,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for SQLAlchemy ORM models."""


JSONType = JSONB().with_variant(JSON(), "sqlite")


class Symbol(Base):
    __tablename__ = "symbols"

    symbol: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    market_cap: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    float_shares: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    sector: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    filings: Mapped[list["FilingNLP"]] = relationship(back_populates="symbol_rel")
    wsb_signals: Mapped[list["WSBSignal"]] = relationship(back_populates="symbol_rel")
    candidates: Mapped[list["Candidate"]] = relationship(back_populates="symbol_rel")
    trades: Mapped[list["Trade"]] = relationship(back_populates="symbol_rel")


class FilingNLP(Base):
    __tablename__ = "filings_nlp"

    filing_id: Mapped[str] = mapped_column(String, primary_key=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("symbols.symbol"), nullable=False)
    filed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    filing_type: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    headline: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    sentiment_score: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )

    symbol_rel: Mapped["Symbol"] = relationship(back_populates="filings")


class WSBSignal(Base):
    __tablename__ = "wsb_signals"

    signal_id: Mapped[str] = mapped_column(String, primary_key=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    symbol: Mapped[str] = mapped_column(ForeignKey("symbols.symbol"), nullable=False)
    mention_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sentiment_score: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    buzz_rank: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    raw_payload: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict)

    symbol_rel: Mapped["Symbol"] = relationship(back_populates="wsb_signals")


class Regime(Base):
    __tablename__ = "regime"

    regime_id: Mapped[str] = mapped_column(String, primary_key=True)
    as_of: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    regime_label: Mapped[str] = mapped_column(String, nullable=False)
    macro_theme: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    volatility_regime: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    liquidity_env: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    regime_features: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class Candidate(Base):
    __tablename__ = "candidates"

    ts: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    symbol: Mapped[str] = mapped_column(
        ForeignKey("symbols.symbol"), primary_key=True, nullable=False
    )
    edge: Mapped[str] = mapped_column(String, primary_key=True)
    direction: Mapped[str] = mapped_column(String, primary_key=True)
    entry: Mapped[float] = mapped_column(Numeric, nullable=False)
    stop: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    tp: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    size_shares: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    risk_budget: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    evidence_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    reflexivity_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    metrics: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict)
    rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    synthesis_reasoning: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    symbol_rel: Mapped["Symbol"] = relationship(back_populates="candidates")


class Trade(Base):
    __tablename__ = "trades"

    trade_id: Mapped[str] = mapped_column(String, primary_key=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    symbol: Mapped[str] = mapped_column(
        ForeignKey("symbols.symbol"), nullable=False, index=True
    )
    direction: Mapped[str] = mapped_column(String, nullable=False)
    entry: Mapped[float] = mapped_column(Numeric, nullable=False)
    stop: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    tp: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    size_shares: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    pnl: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    symbol_rel: Mapped["Symbol"] = relationship(back_populates="trades")
    feedback: Mapped[Optional["LearningFeedback"]] = relationship(
        back_populates="trade", uselist=False
    )


class LearningFeedback(Base):
    __tablename__ = "learning_feedback"

    trade_id: Mapped[str] = mapped_column(
        ForeignKey("trades.trade_id"), primary_key=True
    )
    postmortem_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    nlp_classification_error: Mapped[Optional[bool]] = mapped_column(
        Boolean, nullable=True
    )
    reflexivity_signal_error: Mapped[Optional[bool]] = mapped_column(
        Boolean, nullable=True
    )
    reviewed_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    trade: Mapped["Trade"] = relationship(back_populates="feedback")


__all__ = [
    "Base",
    "Symbol",
    "FilingNLP",
    "WSBSignal",
    "Regime",
    "Candidate",
    "Trade",
    "LearningFeedback",
]

