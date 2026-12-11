import pytest
from fastapi import HTTPException
from sqlalchemy import event

from app.services.authorization_read_cache import (
    AUTHZ_READ_CACHE_KEY,
    authorization_read_cache,
)
from app.services.organization_access_summary_service import (
    ORGANIZATION_CAPABILITIES,
    access_summary,
)
from app.services.organization_authorization_service import (
    has_capability,
    permitted_location_ids,
)
from app.services.quality_workspace_access_service import quality_workspace_access
from tests.test_client_permission_authorization import _assign_company_profile
from tests.test_organization_api import _bootstrap_admin, _company, _user
from tests.test_quality_templates import _location


def _uncached_summary(db, user) -> dict[str, bool]:
    quality = quality_workspace_access(db, user)
    expected: dict[str, bool] = {}
    for code in ORGANIZATION_CAPABILITIES:
        if code.startswith("quality."):
            _, section, operation = code.split(".")
            scope = quality.sections[section]
            expected[code] = scope.can_read if operation == "read" else scope.can_manage
        elif code == "locations.read":
            expected[code] = quality.can_read_locations
        elif code.startswith(("work.", "time.")):
            try:
                locations = permitted_location_ids(db, user, code)
                expected[code] = locations is None or bool(locations)
            except HTTPException as error:
                if error.status_code not in {403, 404}:
                    raise
                expected[code] = False
        else:
            expected[code] = has_capability(db, user, code)
    return expected


def _count_queries(db, fn) -> tuple[object, int]:
    count = 0

    def _on_execute(*_args):
        nonlocal count
        count += 1

    bind = db.get_bind()
    event.listen(bind, "before_cursor_execute", _on_execute)
    try:
        result = fn()
    finally:
        event.remove(bind, "before_cursor_execute", _on_execute)
    return result, count


def test_access_summary_query_budget_for_admin_and_explicit_profile(db):
    company = _company(db, "budget-company")
    admin = _bootstrap_admin(db, company, "budget-admin")
    member = _user(db, company, "budget-member", 3)
    site = _location(db, company, "Budget site")
    _assign_company_profile(
        db,
        company=company,
        admin=admin,
        user=member,
        name="Scoped member",
        permission_codes={"work.read", "quality.templates.read", "access.members.read"},
        scope_type="location",
        scope_id=site.id,
    )
    db.expire_all()

    admin_summary, admin_queries = _count_queries(db, lambda: access_summary(db, admin))
    assert admin_queries <= 25, f"Admin access_summary executed {admin_queries} SQL queries"
    assert admin_summary["access.members.manage"] is True

    db.expire_all()
    member_summary, member_queries = _count_queries(db, lambda: access_summary(db, member))
    assert member_queries <= 25, f"Explicit profile access_summary executed {member_queries} SQL queries"
    db.expire_all()
    assert member_summary == _uncached_summary(db, member)
    assert member_summary["work.read"] is True
    assert member_summary["work.manage"] is False
    assert member_summary["access.members.manage"] is False


@pytest.mark.parametrize("role_id", [1, 2, 3])
def test_access_summary_matches_uncached_legacy_roles(db, role_id):
    company = _company(db, f"legacy-equiv-{role_id}")
    user = (
        _bootstrap_admin(db, company, f"legacy-admin-{role_id}")
        if role_id == 1
        else _user(db, company, f"legacy-user-{role_id}", role_id)
    )
    db.expire_all()
    cached = access_summary(db, user)
    db.expire_all()
    uncached = _uncached_summary(db, user)
    assert cached == uncached


def test_access_summary_matches_uncached_explicit_profiles_and_denials(db):
    company = _company(db, "profile-equiv")
    admin = _bootstrap_admin(db, company, "profile-equiv-admin")
    scoped_user = _user(db, company, "profile-equiv-scoped", 3)
    denied_user = _user(db, company, "profile-equiv-denied", 2)
    site = _location(db, company, "Equiv site")

    _assign_company_profile(
        db,
        company=company,
        admin=admin,
        user=scoped_user,
        name="Scoped work & quality",
        permission_codes={"work.read", "quality.incidents.manage", "locations.read"},
        scope_type="location",
        scope_id=site.id,
    )
    _assign_company_profile(
        db,
        company=company,
        admin=admin,
        user=denied_user,
        name="Inventory only",
        permission_codes={"inventory.read"},
    )

    for target_user in (scoped_user, denied_user):
        db.expire_all()
        cached = access_summary(db, target_user)
        db.expire_all()
        uncached = _uncached_summary(db, target_user)
        assert cached == uncached

    assert access_summary(db, denied_user)["work.read"] is False
    assert access_summary(db, denied_user)["inventory.read"] is True


def test_authz_read_cache_cleans_up_db_info_on_return_and_exception(db):
    company = _company(db, "cache-cleanup")
    admin = _bootstrap_admin(db, company, "cache-cleanup-admin")

    assert AUTHZ_READ_CACHE_KEY not in db.info
    access_summary(db, admin)
    assert AUTHZ_READ_CACHE_KEY not in db.info

    with pytest.raises(RuntimeError, match="boom"):
        with authorization_read_cache(db):
            assert AUTHZ_READ_CACHE_KEY in db.info
            raise RuntimeError("boom")
    assert AUTHZ_READ_CACHE_KEY not in db.info
