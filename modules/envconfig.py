"""Morut env helpers — prefer MORUT_* names, keep RGH_* as backward-compatible aliases."""
from __future__ import annotations
import os
from typing import Optional


def env(key: str, default: Optional[str] = None) -> Optional[str]:
    """Read MORUT_<key> first, then RGH_<key>, then default.

    Example: env("UI_SECRET") checks MORUT_UI_SECRET then RGH_UI_SECRET.
    """
    for prefix in ("MORUT_", "RGH_"):
        v = os.environ.get(prefix + key)
        if v is not None and v != "":
            return v
    return default


def env_bool(key: str, default: bool = False) -> bool:
    v = env(key)
    if v is None:
        return default
    return v.lower() in ("1", "true", "yes", "on")


def env_int(key: str, default: int) -> int:
    v = env(key)
    if v is None:
        return default
    try:
        return int(v)
    except ValueError:
        return default


# Branding constants (user-facing)
PRODUCT_NAME = "Morut"
PRODUCT_LONG = "Morut Hospital"
CONSOLE_NAME = "Morut Ops Console"
HOSPITAL_NAME = "Morut"  # short brand; use PRODUCT_LONG where a fuller name fits
