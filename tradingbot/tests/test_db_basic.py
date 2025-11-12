from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sys

from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tradingbot.db.models import Base, Candidate, Symbol  # noqa: E402
from tradingbot.db.session import get_engine  # noqa: E402


def create_sqlite_session():
    engine = get_engine(database_url="sqlite:///:memory:")
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(
        bind=engine, future=True, autocommit=False, autoflush=False
    )
    return engine, TestingSession


def test_symbol_crud_roundtrip():
    engine, TestingSession = create_sqlite_session()
    try:
        with TestingSession() as session:
            symbol = Symbol(
                symbol="AAPL",
                name="Apple Inc.",
                market_cap=2_500_000_000_000,
                float_shares=16_000_000_000,
                sector="Technology",
            )
            session.add(symbol)
            session.commit()

        with TestingSession() as session:
            loaded = session.get(Symbol, "AAPL")
            assert loaded is not None
            assert loaded.name == "Apple Inc."
            assert loaded.sector == "Technology"

            session.delete(loaded)
            session.commit()

        with TestingSession() as session:
            assert session.get(Symbol, "AAPL") is None
    finally:
        Base.metadata.drop_all(engine)


def test_candidate_crud_roundtrip():
    engine, TestingSession = create_sqlite_session()
    ts = datetime(2024, 1, 1, 15, 30)
    try:
        with TestingSession() as session:
            session.add(Symbol(symbol="MSFT", name="Microsoft", sector="Technology"))
            session.commit()

        with TestingSession() as session:
            candidate = Candidate(
                ts=ts,
                symbol="MSFT",
                edge="breakout",
                direction="long",
                entry=380.5,
                stop=370.0,
                tp=400.0,
                size_shares=100,
                risk_budget=5000.0,
                evidence_score=4,
                reflexivity_score=3,
                metrics={"rsi": 65, "atr": 4.2},
                rationale="Strong earnings momentum.",
                synthesis_reasoning="Aligns with macro tech bid.",
            )
            session.add(candidate)
            session.commit()

        with TestingSession() as session:
            key = (ts, "MSFT", "breakout", "long")
            loaded = session.get(Candidate, key)
            assert loaded is not None
            assert loaded.metrics["rsi"] == 65

            loaded.tp = 405.0
            session.commit()

        with TestingSession() as session:
            loaded = session.get(Candidate, (ts, "MSFT", "breakout", "long"))
            assert loaded.tp == 405.0
    finally:
        Base.metadata.drop_all(engine)

