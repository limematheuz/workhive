from fastapi import Depends, APIRouter, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from app.api.deps import (
    ActiveUser,
    AsyncActiveUser,
    get_async_db,
    get_db,
)
from app.api.pagination import PaginationLimit, PaginationOffset
from app.schemas.location import LocationCreate, LocationUpdate, LocationResponse
from app.schemas.company import CompanyPartnerResponse
from app.schemas.user import UserResponse
from app.services import (
    location_service,
    location_response_service,
    organization_authorization_service,
)
from app.models.user import User
from app.services import location_access_service
from app.services.authorization_read_cache import authorization_read_cache
from app.services.user_scope import is_platform_superadmin, scoped_company_id

router = APIRouter()
@router.get("/", response_model=list[LocationResponse])
async def read_locations(
    client_id: int | None = None,
    skip: PaginationOffset = 0,
    limit: PaginationLimit = 100,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = AsyncActiveUser,
):
    if is_platform_superadmin(current_user):
        return []

    def operation(sync_db: Session):
        with authorization_read_cache(sync_db):
            permitted_location_ids, work_manage_location_ids, _ = organization_authorization_service.resolve_location_capabilities(
                sync_db, current_user, read_capability="locations.read", manage_capability="work.manage"
            )
            locations = location_service.get_locations(
                sync_db,
                scoped_company_id(current_user),
                client_id,
                skip,
                limit,
                permitted_location_ids,
            )
            return location_response_service.build_location_responses(
                sync_db, current_user, locations, work_manage_location_ids=work_manage_location_ids,
            )

    return await db.run_sync(operation)


@router.get("/{location_id}", response_model=LocationResponse)
async def read_location(
    location_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = AsyncActiveUser,
):
    def operation(sync_db: Session):
        location_access_service.require_accessible_location(
            sync_db, current_user, location_id
        )
        organization_authorization_service.require_capability(
            sync_db,
            current_user,
            "locations.read",
            scope_type="location",
            scope_id=location_id,
        )
        location = location_service.get_location(
            sync_db,
            location_id,
            scoped_company_id(current_user),
        )
        _, work_manage_location_ids, _ = organization_authorization_service.resolve_location_capabilities(
            sync_db, current_user, read_capability="locations.read", manage_capability="work.manage"
        )
        return location_response_service.build_location_response(
            sync_db, current_user, location,
            work_manage_location_ids=work_manage_location_ids,
        )

    return await db.run_sync(operation)


@router.post("/", response_model=LocationResponse, status_code=status.HTTP_201_CREATED)
def create_location(
    location_data: LocationCreate,
    db: Session = Depends(get_db),
    current_user: User = ActiveUser,
):
    organization_authorization_service.require_capability(
        db, current_user, "locations.manage"
    )
    company_id = scoped_company_id(current_user)
    return location_service.create_location(db, company_id, location_data)


@router.patch("/{location_id}", response_model=LocationResponse)
def update_location(
    location_id: int,
    location_update: LocationUpdate,
    db: Session = Depends(get_db),
    current_user: User = ActiveUser,
):
    organization_authorization_service.require_capability(
        db,
        current_user,
        "locations.manage",
        scope_type="location",
        scope_id=location_id,
    )
    location_access_service.require_location_owner(db, current_user, location_id)
    company_id = scoped_company_id(current_user)
    return location_service.update_location(
        db, location_id, location_update, company_id
    )


@router.delete("/{location_id}", response_model=LocationResponse)
def delete_location(
    location_id: int,
    db: Session = Depends(get_db),
    current_user: User = ActiveUser
):
    organization_authorization_service.require_capability(
        db,
        current_user,
        "locations.manage",
        scope_type="location",
        scope_id=location_id,
    )
    location_access_service.require_location_owner(db, current_user, location_id)
    company_id = scoped_company_id(current_user)
    return location_service.delete_location(db, location_id, company_id)


@router.get("/{location_id}/users", response_model=list[UserResponse])
async def read_location_users(
    location_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = AsyncActiveUser,
):
    def operation(sync_db: Session):
        location_access_service.require_accessible_location(
            sync_db,
            current_user,
            location_id,
        )
        organization_authorization_service.require_capability(
            sync_db,
            current_user,
            "locations.read",
            scope_type="location",
            scope_id=location_id,
        )

        from app.models.location import Location

        location = sync_db.query(Location).filter(Location.id == location_id).first()
        if not location:
            raise HTTPException(status_code=404, detail="Location not found")
        if not current_user.company_id:
            return []

        from app.models.user import User as DBUser

        return (
            sync_db.query(DBUser)
            .filter(
                DBUser.company_id == current_user.company_id,
                DBUser.is_active.is_(True),
            )
            .all()
        )

    return await db.run_sync(operation)


@router.get(
    "/{location_id}/service-providers",
    response_model=list[CompanyPartnerResponse],
)
async def read_location_service_providers(
    location_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = AsyncActiveUser,
):
    def operation(sync_db: Session):
        location_access_service.require_accessible_location(
            sync_db, current_user, location_id
        )
        organization_authorization_service.require_capability(
            sync_db,
            current_user,
            "locations.read",
            scope_type="location",
            scope_id=location_id,
        )
        return location_service.get_location_service_providers(
            sync_db,
            current_user,
            location_id,
        )

    return await db.run_sync(operation)
