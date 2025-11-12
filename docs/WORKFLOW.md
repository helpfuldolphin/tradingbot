# Workflow Guide

## Regime Gate

The `mvb regime-snapshot` command computes the current macro regime by sampling volatility and liquidity indicators, applies configurable thresholds, persists a snapshot record to the `regime` table, and emits the resulting flags as JSON.

### Thresholds

| Indicator                    | Green → Caution                     | Caution → Red                      | Env Override                        |
|-----------------------------|-------------------------------------|------------------------------------|-------------------------------------|
| VIX level                   | `< REGIME_VIX_CAUTION`              | `>= REGIME_VIX_RED`                | `REGIME_VIX_CAUTION`, `REGIME_VIX_RED` |
| SPY options vol percentile  | `< REGIME_SPY_OPTIONS_VOL_CAUTION`  | `>= REGIME_SPY_OPTIONS_VOL_RED`    | `REGIME_SPY_OPTIONS_VOL_CAUTION`, `REGIME_SPY_OPTIONS_VOL_RED` |
| Liquidity score             | `>= REGIME_LIQUIDITY_CAUTION`       | `< REGIME_LIQUIDITY_RED`           | `REGIME_LIQUIDITY_CAUTION`, `REGIME_LIQUIDITY_RED` |

Threshold defaults are defined in `tradingbot/config.py`. Override them via environment variables prior to invoking the CLI or running the orchestrator.

### Required Inputs

Set the latest indicator readings with:

```
set REGIME_VIX_LEVEL=19.2
set REGIME_SPY_OPTIONS_VOL_PCTILE=45.0
set REGIME_LIQUIDITY_SCORE=0.72
```

(Use `export` on UNIX shells.)

### Sample Output

```
> mvb regime-snapshot
{
  "liquidity_flag": true,
  "regime_flag": false,
  "spy_options_vol_pctile": 78.0,
  "vix": 26.4
}
```

Each invocation also persists a new row to the `regime` table with extended metadata (per-factor regimes, volatility/liquidity descriptors, and the raw inputs) for downstream analytics.
# Workflow

## Daily Operations

> TODO: Describe the daily orchestration phases and dependencies.

## Backtesting

> TODO: Outline research loops, datasets, and reproducibility checks.

## Incident Response

> TODO: Specify postmortems, telemetry review, and remediation steps.
