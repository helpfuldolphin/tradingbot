"""Configuration management powered by Pydantic settings."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseSettings, Field


_BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BASE_DIR / ".env", override=False)


class Settings(BaseSettings):
    postgres_host: str = Field("localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(5432, alias="POSTGRES_PORT")
    postgres_db: str = Field("tradingbot", alias="POSTGRES_DB")
    postgres_user: str = Field("trader", alias="POSTGRES_USER")
    postgres_password: str = Field("traderpw", alias="POSTGRES_PASSWORD")
    polygon_api_key: str | None = Field(None, alias="POLYGON_API_KEY")
    orats_api_key: str | None = Field(None, alias="ORATS_API_KEY")
    apewisdom_api_key: str | None = Field(None, alias="APEWISDOM_API_KEY")
    altindex_api_key: str | None = Field(None, alias="ALTINDEX_API_KEY")
    ibkr_gateway_host: str = Field("127.0.0.1", alias="IBKR_GATEWAY_HOST")
    ibkr_gateway_port: int = Field(7497, alias="IBKR_GATEWAY_PORT")
    regime_vix_caution: float = Field(20.0, alias="REGIME_VIX_CAUTION")
    regime_vix_red: float = Field(30.0, alias="REGIME_VIX_RED")
    regime_spy_vol_caution: float = Field(
        60.0, alias="REGIME_SPY_OPTIONS_VOL_CAUTION"
    )
    regime_spy_vol_red: float = Field(80.0, alias="REGIME_SPY_OPTIONS_VOL_RED")
    regime_liquidity_caution: float = Field(
        0.6, alias="REGIME_LIQUIDITY_CAUTION"
    )
    regime_liquidity_red: float = Field(0.4, alias="REGIME_LIQUIDITY_RED")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached instance of the application settings."""

    return Settings()
