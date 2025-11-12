"""init

Revision ID: 20251112_000001
Revises:
Create Date: 2025-11-12 13:13:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "20251112_000001"
down_revision = None
branch_labels = None
depends_on = None


json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "symbols",
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("market_cap", sa.Numeric(), nullable=True),
        sa.Column("float_shares", sa.Numeric(), nullable=True),
        sa.Column("sector", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("symbol"),
    )

    op.create_table(
        "filings_nlp",
        sa.Column("filing_id", sa.String(), nullable=False),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("filed_at", sa.DateTime(), nullable=False),
        sa.Column("filing_type", sa.String(), nullable=True),
        sa.Column("headline", sa.String(), nullable=True),
        sa.Column("sentiment_score", sa.Numeric(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("metadata", json_type, nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["symbol"], ["symbols.symbol"]),
        sa.PrimaryKeyConstraint("filing_id"),
    )

    op.create_table(
        "regime",
        sa.Column("regime_id", sa.String(), nullable=False),
        sa.Column("as_of", sa.DateTime(), nullable=False),
        sa.Column("regime_label", sa.String(), nullable=False),
        sa.Column("macro_theme", sa.String(), nullable=True),
        sa.Column("volatility_regime", sa.String(), nullable=True),
        sa.Column("liquidity_env", sa.String(), nullable=True),
        sa.Column("confidence", sa.Numeric(), nullable=True),
        sa.Column("regime_features", json_type, nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("regime_id"),
    )

    op.create_table(
        "wsb_signals",
        sa.Column("signal_id", sa.String(), nullable=False),
        sa.Column("captured_at", sa.DateTime(), nullable=False),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("mention_count", sa.Integer(), nullable=True),
        sa.Column("sentiment_score", sa.Numeric(), nullable=True),
        sa.Column("buzz_rank", sa.Numeric(), nullable=True),
        sa.Column("raw_payload", json_type, nullable=True),
        sa.ForeignKeyConstraint(["symbol"], ["symbols.symbol"]),
        sa.PrimaryKeyConstraint("signal_id"),
    )

    op.create_table(
        "candidates",
        sa.Column("ts", sa.DateTime(), nullable=False),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("edge", sa.String(), nullable=False),
        sa.Column("direction", sa.String(), nullable=False),
        sa.Column("entry", sa.Numeric(), nullable=False),
        sa.Column("stop", sa.Numeric(), nullable=True),
        sa.Column("tp", sa.Numeric(), nullable=True),
        sa.Column("size_shares", sa.Integer(), nullable=True),
        sa.Column("risk_budget", sa.Numeric(), nullable=True),
        sa.Column("evidence_score", sa.Integer(), nullable=True),
        sa.Column("reflexivity_score", sa.Integer(), nullable=True),
        sa.Column("metrics", json_type, nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("synthesis_reasoning", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["symbol"], ["symbols.symbol"]),
        sa.PrimaryKeyConstraint("ts", "symbol", "edge", "direction"),
    )

    op.create_table(
        "trades",
        sa.Column("trade_id", sa.String(), nullable=False),
        sa.Column("opened_at", sa.DateTime(), nullable=False),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("direction", sa.String(), nullable=False),
        sa.Column("entry", sa.Numeric(), nullable=False),
        sa.Column("stop", sa.Numeric(), nullable=True),
        sa.Column("tp", sa.Numeric(), nullable=True),
        sa.Column("size_shares", sa.Integer(), nullable=True),
        sa.Column("pnl", sa.Numeric(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["symbol"], ["symbols.symbol"]),
        sa.PrimaryKeyConstraint("trade_id"),
    )
    op.create_index(op.f("ix_trades_symbol"), "trades", ["symbol"], unique=False)

    op.create_table(
        "learning_feedback",
        sa.Column("trade_id", sa.String(), nullable=False),
        sa.Column("postmortem_notes", sa.Text(), nullable=True),
        sa.Column("nlp_classification_error", sa.Boolean(), nullable=True),
        sa.Column("reflexivity_signal_error", sa.Boolean(), nullable=True),
        sa.Column("reviewed_date", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["trade_id"], ["trades.trade_id"]),
        sa.PrimaryKeyConstraint("trade_id"),
    )


def downgrade() -> None:
    op.drop_table("learning_feedback")
    op.drop_index(op.f("ix_trades_symbol"), table_name="trades")
    op.drop_table("trades")
    op.drop_table("candidates")
    op.drop_table("wsb_signals")
    op.drop_table("regime")
    op.drop_table("filings_nlp")
    op.drop_table("symbols")

