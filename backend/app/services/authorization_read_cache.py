"""Request-scoped memoization for authorization summary reads."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeVar

from fastapi import HTTPException
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from app.models.company_membership import CompanyMembership


AUTHZ_READ_CACHE_KEY = "authz_read_cache"
T = TypeVar("T")


@dataclass(frozen=True)
class _CachedHTTPDeny:
    status_code: int
    detail: object
    headers: dict[str, str] | None


@contextmanager
def authorization_read_cache(db: Session) -> Iterator[dict[tuple[Hashable, ...], object]]:
    """Scope a temporary authorization read cache to a single summary call."""

    had_previous = AUTHZ_READ_CACHE_KEY in db.info
    previous = db.info.get(AUTHZ_READ_CACHE_KEY)
    cache: dict[tuple[Hashable, ...], object] = (
        previous if isinstance(previous, dict) else {}
    )
    db.info[AUTHZ_READ_CACHE_KEY] = cache
    try:
        yield cache
    finally:
        if had_previous:
            db.info[AUTHZ_READ_CACHE_KEY] = previous
        else:
            db.info.pop(AUTHZ_READ_CACHE_KEY, None)


def is_authz_read_cache_active(db: Session) -> bool:
    return isinstance(db.info.get(AUTHZ_READ_CACHE_KEY), dict)


def cached_authz_read(
    db: Session,
    key: tuple[Hashable, ...],
    loader: Callable[[], T],
) -> T:
    """Return a memoized read result when an authorization read cache is active."""

    cache = db.info.get(AUTHZ_READ_CACHE_KEY)
    if not isinstance(cache, dict):
        return loader()

    if key in cache:
        cached = cache[key]
        if isinstance(cached, _CachedHTTPDeny):
            raise HTTPException(
                status_code=cached.status_code,
                detail=cached.detail,
                headers=dict(cached.headers) if cached.headers else None,
            )
        return cached  # type: ignore[return-value]

    try:
        value = loader()
    except HTTPException as exc:
        cache[key] = _CachedHTTPDeny(
            status_code=exc.status_code,
            detail=exc.detail,
            headers=dict(exc.headers) if exc.headers else None,
        )
        raise

    cache[key] = value
    return value


def _membership_permission_snapshot(
    db: Session,
    *,
    company_id: int,
    membership: CompanyMembership,
) -> tuple[bool, list[tuple[str, bool, str, str, int]]]:
    from app.repositories import organization as organization_repo

    def load() -> tuple[bool, list[tuple[str, bool, str, str, int]]]:
        is_admin_member = (
            membership.company_id == company_id
            and membership.access_class == "admin"
            and membership.status == "active"
        )
        rows = organization_repo.list_active_permission_scope_rows(
            db, company_id=company_id, membership_id=membership.id
        )
        return is_admin_member, rows

    return cached_authz_read(
        db,
        ("membership_permission_snapshot", company_id, membership.id),
        load,
    )


def cached_has_permission_in_scope(
    db: Session,
    *,
    company_id: int,
    membership: CompanyMembership,
    permission_code: str,
    scope_type: str,
    scope_id: int,
    require_system_profile: bool = False,
) -> bool:
    if not is_authz_read_cache_active(db):
        from app.repositories import organization as organization_repo

        return organization_repo.has_permission_in_scope(
            db,
            company_id=company_id,
            membership_id=membership.id,
            permission_code=permission_code,
            scope_type=scope_type,
            scope_id=scope_id,
            require_system_profile=require_system_profile,
        )

    is_admin_member, rows = _membership_permission_snapshot(
        db, company_id=company_id, membership=membership
    )
    if require_system_profile and not is_admin_member:
        return False
    for code, is_system, profile_name, row_scope_type, row_scope_id in rows:
        if code != permission_code:
            continue
        if require_system_profile and (
            not is_system or profile_name != "Administrador de empresa"
        ):
            continue
        if (row_scope_type == "company" and row_scope_id == company_id) or (
            row_scope_type == scope_type and row_scope_id == scope_id
        ):
            return True
    return False


def cached_list_permission_scope_ids(
    db: Session,
    *,
    company_id: int,
    membership: CompanyMembership,
    permission_code: str,
    scope_type: str,
    require_system_profile: bool = False,
) -> list[int]:
    if not is_authz_read_cache_active(db):
        from app.repositories import organization as organization_repo

        return organization_repo.list_permission_scope_ids(
            db,
            company_id=company_id,
            membership_id=membership.id,
            permission_code=permission_code,
            scope_type=scope_type,
            require_system_profile=require_system_profile,
        )

    is_admin_member, rows = _membership_permission_snapshot(
        db, company_id=company_id, membership=membership
    )
    if require_system_profile and not is_admin_member:
        return []
    return sorted(
        {
            row_scope_id
            for code, is_system, profile_name, row_scope_type, row_scope_id in rows
            if code == permission_code
            and row_scope_type == scope_type
            and (
                not require_system_profile
                or (is_system and profile_name == "Administrador de empresa")
            )
        }
    )


def cached_legacy_viewer_location_ids(
    db: Session,
    *,
    company_id: int,
    user_id: int,
) -> set[int]:
    from app.repositories.organization_legacy_viewer_locations import (
        list_legacy_viewer_location_ids,
    )

    return cached_authz_read(
        db,
        ("legacy_viewer_locations", company_id, user_id),
        lambda: list_legacy_viewer_location_ids(
            db, company_id=company_id, user_id=user_id
        ),
    )


def cached_list_location_ids_for_organization_scopes(
    db: Session,
    *,
    company_id: int,
    department_ids: set[int],
    team_ids: set[int],
) -> list[int]:
    from app.repositories import organization as organization_repo

    return cached_authz_read(
        db,
        (
            "org_scope_locations",
            company_id,
            frozenset(department_ids),
            frozenset(team_ids),
        ),
        lambda: organization_repo.list_location_ids_for_organization_scopes(
            db,
            company_id=company_id,
            department_ids=department_ids,
            team_ids=team_ids,
        ),
    )
