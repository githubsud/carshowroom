"""Car partners: an outside partner in one specific car (D-136, D-137, P-16, SHARIA R-8)."""

from contextlib import AbstractContextManager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse, Response
from sqlalchemy import Connection

from app.api.deps import TenantContext, get_database, require, require_any, require_writable
from app.core.errors import permission_denied
from app.db.session import Database
from app.domain.car_partners import CarPartnerBuyoutIn, CarPartnerIn, CarPartnerOut, CarPartnerTermsIn, CarPartnerTxIn
from app.domain.finance import PostingResult, Preview
from app.domain.permissions import Permission
from app.services import car_partners, idempotency

router = APIRouter(tags=["car partners"])
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]


def _tx(db: Database, ctx: TenantContext) -> AbstractContextManager[Connection]:
    return db.transaction(user_id=ctx.user.id, tenant_id=ctx.tenant_id)


@router.get("/vehicles/{vehicle_id}/partner", response_model=CarPartnerOut | None)
def get_partner(
    vehicle_id: UUID,
    ctx: TenantContext = Depends(require(Permission.PARTNER_VIEW_ALL)),
    db: Database = Depends(get_database),
) -> CarPartnerOut | None:
    with _tx(db, ctx) as conn:
        return car_partners.get_for_vehicle(conn, vehicle_id)


@router.post("/vehicles/{vehicle_id}/partner", response_model=CarPartnerOut, status_code=201)
def add_partner(
    vehicle_id: UUID,
    payload: CarPartnerIn,
    ctx: TenantContext = Depends(require(Permission.PARTNER_TRANSACT)),
    db: Database = Depends(get_database),
) -> CarPartnerOut:
    require_writable(ctx)
    with _tx(db, ctx) as conn:
        return car_partners.add(conn, vehicle_id, payload)


@router.put("/vehicles/{vehicle_id}/partner/terms", response_model=CarPartnerOut)
def update_terms(
    vehicle_id: UUID,
    payload: CarPartnerTermsIn,
    ctx: TenantContext = Depends(require(Permission.PARTNER_TRANSACT)),
    db: Database = Depends(get_database),
) -> CarPartnerOut:
    require_writable(ctx)
    with _tx(db, ctx) as conn:
        return car_partners.update_terms(conn, vehicle_id, payload)


@router.delete("/vehicles/{vehicle_id}/partner", status_code=204)
def remove_partner(
    vehicle_id: UUID,
    ctx: TenantContext = Depends(require(Permission.PARTNER_TRANSACT)),
    db: Database = Depends(get_database),
) -> Response:
    require_writable(ctx)
    with _tx(db, ctx) as conn:
        car_partners.remove(conn, vehicle_id)
    return Response(status_code=204)


@router.post("/vehicles/{vehicle_id}/partner/transactions/preview", response_model=Preview)
def preview_transaction(
    vehicle_id: UUID,
    payload: CarPartnerTxIn,
    ctx: TenantContext = Depends(require(Permission.PARTNER_TRANSACT)),
    db: Database = Depends(get_database),
) -> Preview:
    with _tx(db, ctx) as conn:
        return car_partners.preview_tx(conn, vehicle_id, payload, with_lines=ctx.can(Permission.JOURNAL_VIEW))


@router.post(
    "/vehicles/{vehicle_id}/partner/transactions", response_model=PostingResult[CarPartnerOut], status_code=201
)
def record_transaction(
    vehicle_id: UUID,
    payload: CarPartnerTxIn,
    idempotency_key: IdempotencyKey = None,
    ctx: TenantContext = Depends(require(Permission.PARTNER_TRANSACT)),
    db: Database = Depends(get_database),
) -> JSONResponse:
    require_writable(ctx)
    return idempotency.run(
        db,
        user_id=ctx.user.id,
        tenant_id=ctx.tenant_id,
        key=idempotency_key,
        endpoint=f"POST /vehicles/{vehicle_id}/partner/transactions",
        payload=payload,
        operation=lambda conn: car_partners.record_tx(conn, vehicle_id, payload),
    )


@router.post("/vehicles/{vehicle_id}/partner/buyout/preview", response_model=Preview)
def preview_buyout(
    vehicle_id: UUID,
    payload: CarPartnerBuyoutIn,
    ctx: TenantContext = Depends(require(Permission.PARTNER_TRANSACT)),
    db: Database = Depends(get_database),
) -> Preview:
    with _tx(db, ctx) as conn:
        return car_partners.preview_buyout(conn, vehicle_id, payload, with_lines=ctx.can(Permission.JOURNAL_VIEW))


@router.post("/vehicles/{vehicle_id}/partner/buyout", response_model=PostingResult[CarPartnerOut], status_code=201)
def buyout(
    vehicle_id: UUID,
    payload: CarPartnerBuyoutIn,
    idempotency_key: IdempotencyKey = None,
    ctx: TenantContext = Depends(require(Permission.PARTNER_TRANSACT)),
    db: Database = Depends(get_database),
) -> JSONResponse:
    require_writable(ctx)
    return idempotency.run(
        db,
        user_id=ctx.user.id,
        tenant_id=ctx.tenant_id,
        key=idempotency_key,
        endpoint=f"POST /vehicles/{vehicle_id}/partner/buyout",
        payload=payload,
        operation=lambda conn: car_partners.buyout(conn, vehicle_id, payload),
    )


@router.get("/partners/{partner_id}/cars", response_model=list[CarPartnerOut])
def partner_cars(
    partner_id: UUID,
    ctx: TenantContext = Depends(require_any(Permission.PARTNER_VIEW_ALL, Permission.PARTNER_VIEW_OWN)),
    db: Database = Depends(get_database),
) -> list[CarPartnerOut]:
    if not (ctx.can(Permission.PARTNER_VIEW_ALL) or ctx.partner_id == partner_id):
        raise permission_denied(str(Permission.PARTNER_VIEW_ALL))
    with _tx(db, ctx) as conn:
        return car_partners.list_for_partner(conn, partner_id)
