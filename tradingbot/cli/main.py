"""Command-line interface for the mvb utility."""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Optional

import click

from tradingbot.config import get_settings
from tradingbot.signals.regime import latest_regime
from tradingbot.utils.logging import configure_logging, logger


def _bootstrap_runtime(verbose: bool) -> None:
    """Initialise shared runtime utilities."""

    configure_logging(level="DEBUG" if verbose else "INFO")
    settings = get_settings()
    logger.debug("Loaded settings", settings=settings.dict())


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--verbose", is_flag=True, help="Enable verbose logging output.")
def cli(verbose: bool) -> None:
    """Market vector builder orchestration commands."""

    _bootstrap_runtime(verbose)


@cli.command("daily-run")
@click.option("--as-of", type=click.DateTime(formats=["%Y-%m-%d"]), default=date.today().strftime("%Y-%m-%d"), show_default="today", help="Business date for the orchestration pipeline.")
def daily_run(as_of: datetime) -> None:
    """Run the end-to-end daily pipeline and emit proposed tickets."""

    as_of_date = as_of.date()
    logger.info("Starting daily run for {}", as_of_date)
    stub_tickets = {"date": as_of_date.isoformat(), "tickets": []}
    click.echo(json.dumps(stub_tickets, default=str, indent=2))
    logger.info("Daily run complete")


@cli.command("backtest")
@click.option("--start", "start_date", required=True, type=click.DateTime(formats=["%Y-%m-%d"]), help="Inclusive start date for the backtest window.")
@click.option("--end", "end_date", required=True, type=click.DateTime(formats=["%Y-%m-%d"]), help="Exclusive end date for the backtest window.")
def backtest(start_date: date, end_date: date) -> None:
    """Backtest strategies over the provided window."""

    if start_date >= end_date:
        raise click.BadParameter("end must be after start")

    logger.info("Launching backtest", start=start_date, end=end_date)
    click.echo("Backtest execution placeholder")
    logger.info("Backtest complete")


@cli.command("init-db")
def init_db() -> None:
    """Initialise the database schema using the provided SQL migrations."""

    logger.info("Initialising database schema from tradingbot/db/schema.sql")
    click.echo("Database initialisation placeholder")


@cli.command("postmortem")
@click.option("--run-id", required=False, help="Identifier for the pipeline run to analyse.")
def postmortem(run_id: Optional[str]) -> None:
    """Surface diagnostics and telemetry for past runs."""

    logger.info("Running postmortem", run_id=run_id)
    click.echo("Postmortem placeholder")


@cli.command("regime-snapshot")
def regime_snapshot() -> None:
    """Compute the current market regime snapshot and persist it."""

    try:
        snapshot = latest_regime()
    except RuntimeError as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo(json.dumps(snapshot, indent=2, sort_keys=True))
