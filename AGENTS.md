# Repository Guidelines

## Project Structure & Module Organization
The Python package under `tradingbot/` hosts domain modules (data adapters, risk, signals, telemetry) plus `cli/` entrypoints that back the `mvb` command. Configuration helpers sit in `tradingbot/config.py`, while reusable automation scripts live in `scripts/`. Integration and architecture docs stay in `docs/`, containers in `docker/`, and infrastructure blueprints in `infra/`. Tests mirror the package tree in `tradingbot/tests/`, so every module should have a sibling test module with the same folder layout.

## Build, Test, and Development Commands
- `pip install -r requirements.txt -r requirements-dev.txt` sets up runtime and dev tooling inside an activated `.venv`.
- `scripts\bootstrap.ps1` provisions local services, seeds databases, and syncs env files; rerun after infra changes.
- `mvb init-db` creates or migrates the trading schema; `mvb daily-run` executes the orchestrated workflow for validation.
- `python -m pytest` runs the slim CI-equivalent test suite with coverage; append `-k pattern` for focused runs.
- `pre-commit run --all-files` enforces formatting, static analysis, and lint hooks prior to committing.

## Coding Style & Naming Conventions
Code targets Python 3.11 with strict `mypy` checks enabled. Stick to 88-character lines, Black/isort formatting, and Ruff lint fixes before pushing. Modules and files use `snake_case`, classes use `PascalCase`, and functions/variables stay in `snake_case`. Prefer explicit type hints for public functions, and place shared constants in `tradingbot/lexicon/`.

## Testing Guidelines
Author pytest modules named `test_<unit>.py` under `tradingbot/tests/<module>/`. Aim for meaningful coverage because CI enforces `--cov=tradingbot`; include regression tests for every bug fix. Use fixtures in `tradingbot/tests/conftest.py` (create per package if absent) to share builders. When adding commands, cover both CLI parameter parsing via `CliRunner` and downstream service behavior with fakes.

## Commit & Pull Request Guidelines
Follow conventional commits as seen in `git log` (`feat:`, `chore:`, etc.), using imperative descriptions and scope tags when useful (`feat(cli): add rebalance command`). Each PR should link related issues, describe behavior changes, note configuration migrations, and paste relevant command outputs (e.g., pytest summary). Include screenshots or JSON snippets when touching reporting surfaces, and confirm that bootstrap, tests, and pre-commit all pass locally.

## Security & Configuration Tips
Derive secrets from `.env.example` into a private `.env`; never commit real credentials. Keep API keys within Windows Credential Manager or secret managers referenced by `scripts\bootstrap.ps1`. When editing infra or docker assets, document port or volume changes in `docs/` so operators can update orchestration scripts promptly.
