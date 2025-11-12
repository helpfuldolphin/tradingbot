# tradingbot

> _Badges coming soon_

Deterministic research and execution scaffold for systematic trading. This repository emphasises testing-first workflows, reproducibility, and a Windows-friendly developer experience.

## Quickstart

**Windows (PowerShell)**

```powershell
git clone <repo-url> tradingbot
Set-Location tradingbot
scripts\bootstrap.ps1
mvb init-db
mvb daily-run
```

## Docker Quickstart

```powershell
Set-Location docker
docker compose --profile pgadmin up --build
```

## Project Layout

- `tradingbot/` core Python package and domain modules
- `tradingbot/cli/` Click-based entrypoints (`mvb`)
- `tradingbot/tests/` mirrors package modules with pytest tests
- `docker/` container definitions (`docker-compose.yml`, runtime builds)
- `infra/` reserved for infrastructure-as-code assets
- `docs/` architecture, workflows, and API notes
- `scripts/` automation helpers for local setup

## Guiding Principles

- Enforce determinism and reproducibility across pipelines
- Prefer tests-first and automation over manual steps
- Keep developer ergonomics friendly for Windows-first setups
- Log richly, fail loudly, and surface telemetry for learning loops

## Troubleshooting

- PowerShell here-strings require the opening token (`@'`) or (`@"`) to appear at the end of the line with no trailing characters; the closing token must be on its own line.
- When invoking `Set-Content` with double quotes inside a loop, prefer single-quoted here-strings or escape the inner quotes.
- If `mvb` is missing after bootstrapping, re-run `scripts\bootstrap.ps1` to ensure the editable install succeeded.

## Contributing

- Fork and clone the repository, then run `scripts\bootstrap.ps1` before developing.
- Use feature branches and keep commits focused; run `pre-commit run --all-files` prior to pushing.
- Add or update pytest suites in `tradingbot/tests/` alongside code changes, ensuring deterministic behaviour.

## Next Steps

1. Fill in data adapters, signal generators, and risk engines.
2. Flesh out database models and connect to the persistence layer.
3. Extend CLI commands with concrete orchestration logic and metrics.
4. Document integration points in `docs/` as they materialise.
