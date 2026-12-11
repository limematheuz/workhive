from contextlib import nullcontext

from sqlalchemy import event

from app.services import (
    document_register_service,
    internal_request_service,
    quality_workspace_access_service,
    user_response_service,
)
from tests.test_client_permission_authorization import _assign_company_profile
from tests.test_organization_api import _bootstrap_admin, _company, _headers, _user
from tests.test_quality_templates import _location


def _count_queries(db, fn):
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


def test_build_current_user_response_query_budget_and_equivalence(db, monkeypatch):
    company = _company(db, "me-budget")
    admin = _bootstrap_admin(db, company, "me-budget-admin")
    member = _user(db, company, "me-budget-member", 3)
    admin.email = "me-budget-admin@example.com"
    member.email = "me-budget-member@example.com"
    db.flush()
    site = _location(db, company, "Me site")
    _assign_company_profile(
        db,
        company=company,
        admin=admin,
        user=member,
        name="Scoped member",
        permission_codes={"work.read", "quality.templates.read", "locations.read"},
        scope_type="location",
        scope_id=site.id,
    )

    for target in (admin, member):
        db.expire_all()
        cached_resp, query_count = _count_queries(
            db, lambda: user_response_service.build_current_user_response(db, target)
        )
        assert query_count <= 15, f"build_current_user_response ran {query_count} queries"

        with monkeypatch.context() as mp:
            mp.setattr(user_response_service, "authorization_read_cache", lambda _db: nullcontext())
            mp.setattr(
                quality_workspace_access_service,
                "authorization_read_cache",
                lambda _db: nullcontext(),
            )
            db.expire_all()
            uncached_resp = user_response_service.build_current_user_response(db, target)
        assert cached_resp.model_dump() == uncached_resp.model_dump()


def test_quality_workspace_access_query_budget(db):
    company = _company(db, "quality-budget")
    admin = _bootstrap_admin(db, company, "quality-budget-admin")
    member = _user(db, company, "quality-budget-member", 3)
    site = _location(db, company, "Quality budget site")
    _assign_company_profile(
        db,
        company=company,
        admin=admin,
        user=member,
        name="Quality scoped",
        permission_codes={"quality.incidents.read", "quality.templates.manage"},
        scope_type="location",
        scope_id=site.id,
    )

    for target in (admin, member):
        db.expire_all()
        _, query_count = _count_queries(
            db, lambda: quality_workspace_access_service.quality_workspace_access(db, target)
        )
        assert query_count <= 15, f"quality_workspace_access ran {query_count} queries"


def test_clients_access_endpoint_query_budget(client, db):
    company = _company(db, "clients-budget")
    admin = _bootstrap_admin(db, company, "clients-budget-admin")
    headers = _headers(admin)
    db.expire_all()
    response, query_count = _count_queries(
        db, lambda: client.get("/api/v1/clients/access", headers=headers)
    )
    assert response.status_code == 200, response.text
    assert query_count <= 15, f"/api/v1/clients/access ran {query_count} queries"


def test_locations_listing_is_constant_queries_across_ten_locations(client, db):
    company = _company(db, "locations-budget")
    admin = _bootstrap_admin(db, company, "locations-budget-admin")
    member = _user(db, company, "locations-budget-member", 3)
    sites = [_location(db, company, f"Site {idx}") for idx in range(10)]
    allowed_site = sites[3]

    _assign_company_profile(
        db,
        company=company,
        admin=admin,
        user=member,
        name="Read all locations",
        permission_codes={"locations.read"},
    )
    _assign_company_profile(
        db,
        company=company,
        admin=admin,
        user=member,
        name="Manage one location",
        permission_codes={"locations.manage"},
        scope_type="location",
        scope_id=allowed_site.id,
    )

    headers = _headers(member)
    db.expire_all()
    response, query_count = _count_queries(
        db, lambda: client.get("/api/v1/locations/", headers=headers)
    )
    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 10
    # resolve_location_capabilities runs outside authorization_read_cache so
    # explicit permission-code SQL checks remain observable; build_location_responses
    # still keeps per-location authorization O(1) across all 10 rows.
    assert query_count <= 24, f"/api/v1/locations/ with 10 rows ran {query_count} queries"
    assert {row["id"]: row["can_manage_location"] for row in rows} == {
        site.id: site.id == allowed_site.id for site in sites
    }


def test_internal_requests_access_and_document_register_read_query_budgets(db):
    company = _company(db, "workspace-reads-budget")
    admin = _bootstrap_admin(db, company, "workspace-reads-admin")

    db.expire_all()
    _, ir_queries = _count_queries(
        db, lambda: internal_request_service.access(db, admin)
    )
    assert ir_queries <= 10, f"internal_request_service.access ran {ir_queries} queries"

    db.expire_all()
    _, doc_queries = _count_queries(
        db, lambda: document_register_service.read(db, admin)
    )
    assert doc_queries <= 20, f"document_register_service.read ran {doc_queries} queries"
