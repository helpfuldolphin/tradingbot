from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterable, Mapping, Optional

from alembic import command
from alembic.config import Config
from sqlalchemy.exc import SQLAlchemyError

from tradingbot.db.session import get_engine
from tradingbot.telemetry.learning_loop import log_postmortem


DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parent / "tradingbot" / "db" / "schema.sql"
DEFAULT_ALEMBIC_INI = Path(__file__).resolve().parent / "alembic.ini"


def _iter_statements(sql: str) -> Iterable[str]:
    for statement in (segment.strip() for segment in sql.split(";")):
        if statement:
            yield statement


def run_schema_sql(engine_url: Optional[str] = None, schema_path: Optional[Path] = None) -> None:
    schema_file = schema_path or DEFAULT_SCHEMA_PATH
    if not schema_file.exists():
        raise FileNotFoundError(f"Schema file not found: {schema_file}")

    sql = schema_file.read_text()
    engine = get_engine(database_url=engine_url)

    try:
        with engine.begin() as connection:
            if connection.dialect.name == "sqlite":
                raw_conn = connection.connection
                raw_conn.executescript(sql)
            else:
                for statement in _iter_statements(sql):
                    connection.exec_driver_sql(statement)
    except SQLAlchemyError as exc:
        raise RuntimeError(f"Failed to initialize database: {exc}") from exc


def run_alembic_upgrade(
    engine_url: Optional[str] = None,
    alembic_ini: Optional[Path] = None,
    revision: str = "head",
) -> None:
    config_path = alembic_ini or DEFAULT_ALEMBIC_INI
    if not config_path.exists():
        raise FileNotFoundError(f"Alembic configuration not found: {config_path}")

    alembic_cfg = Config(str(config_path))
    if engine_url:
        alembic_cfg.set_main_option("sqlalchemy.url", engine_url)
    elif "sqlalchemy.url" not in alembic_cfg.get_section("alembic"):
        # Fallback to env DATABASE_URL as described in alembic/env.py
        pass

    alembic_cfg.set_main_option("script_location", str(Path("alembic")))
    command.upgrade(alembic_cfg, revision)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="mvb command line interface for database operations."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser(
        "init-db", help="Initialize the database schema from schema.sql"
    )
    init_parser.add_argument(
        "--database-url",
        dest="database_url",
        default=None,
        help="Override DATABASE_URL for this invocation.",
    )
    init_parser.add_argument(
        "--schema",
        dest="schema_path",
        default=None,
        help="Path to schema.sql (defaults to tradingbot/db/schema.sql).",
    )
    init_parser.add_argument(
        "--migrate",
        dest="migrate",
        action="store_true",
        help="Apply Alembic migrations instead of raw schema SQL.",
    )
    init_parser.add_argument(
        "--alembic-ini",
        dest="alembic_ini",
        default=None,
        help="Custom Alembic INI path (defaults to ./alembic.ini).",
    )

    postmortem_parser = subparsers.add_parser(
        "postmortem",
        help="Persist post-mortem learning feedback for a trade.",
    )
    postmortem_parser.add_argument(
        "--trade-id",
        dest="trade_id",
        required=True,
        help="Identifier for the trade to annotate.",
    )
    postmortem_parser.add_argument(
        "--notes",
        dest="notes",
        required=True,
        help="Free-form post-mortem notes.",
    )
    postmortem_parser.add_argument(
        "--flags",
        dest="flags",
        default="",
        help="Comma-separated key=value pairs (e.g. 'nlp=false,reflex=true').",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "init-db":
        schema_path = Path(args.schema_path) if args.schema_path else None
        if args.migrate:
            alembic_ini = Path(args.alembic_ini) if args.alembic_ini else None
            run_alembic_upgrade(engine_url=args.database_url, alembic_ini=alembic_ini)
        else:
            run_schema_sql(engine_url=args.database_url, schema_path=schema_path)
        return 0

    if args.command == "postmortem":
        flag_mapping = _parse_flags(args.flags)
        log_postmortem(trade_id=args.trade_id, notes=args.notes, flags=flag_mapping)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())


def _parse_flags(raw_flags: str) -> Mapping[str, bool]:
    if not raw_flags:
        return {}

    segments = [
        segment.strip()
        for segment in raw_flags.replace(";", ",").split(",")
        if segment.strip()
    ]
    result: dict[str, bool] = {}
    for segment in segments:
        if "=" not in segment:
            raise ValueError(f"Invalid flag segment '{segment}', expected key=value.")
        key, value = segment.split("=", 1)
        result[key.strip()] = _normalise_bool(value.strip())
    return result


def _normalise_bool(raw_value: str) -> bool:
    lowered = raw_value.lower()
    if lowered in {"1", "true", "yes", "y"}:
        return True
    if lowered in {"0", "false", "no", "n"}:
        return False
    raise ValueError(f"Unsupported boolean literal: {raw_value!r}")

