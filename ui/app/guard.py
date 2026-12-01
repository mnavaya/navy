"""Permission gate via modules.audit.guarded → HTTP 403."""
from __future__ import annotations
from fastapi import HTTPException
from modules import audit
from modules.permissions_ext import can as can_ext


def guard(user: dict | None, perm: str, resource: str) -> None:
    try:
        audit.guarded(user, perm, resource)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e


def any_perm(user: dict | None, *perms: str) -> bool:
    return any(can_ext(user, p) for p in perms)
