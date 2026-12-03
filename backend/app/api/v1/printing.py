"""Receipt printing endpoints (master prompt §6).

Printing is a side effect: these routes only read payments/refunds and write
spool files. They never modify a payment, order or shift.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.db.session import get_session
from app.models.auth import User
from app.schemas.schemas import PrinterListOut, PrintJobOut
from app.services import audit_service, print_service

router = APIRouter(
    tags=["printing"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


@router.get("/print/printers", response_model=PrinterListOut)
def printers(session: Session = Depends(get_session)) -> PrinterListOut:
    """Installed printer queues and the saved selection (read-only)."""
    return print_service.list_printers(session)


@router.post("/print/receipts/{receipt_number}", response_model=PrintJobOut)
def print_receipt(
    receipt_number: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> PrintJobOut:
    job = print_service.enqueue_receipt(session, receipt_number)
    audit_service.record(
        session,
        "print.receipt",
        entity_type="receipt",
        entity_id=receipt_number,
        payload={"job_id": job.id, "status": job.status},
        actor=user.username,
    )
    return job


@router.post("/print/refunds/{refund_id}", response_model=PrintJobOut)
def print_refund(
    refund_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> PrintJobOut:
    job = print_service.enqueue_refund(session, refund_id)
    audit_service.record(
        session,
        "print.refund",
        entity_type="refund",
        entity_id=refund_id,
        payload={"job_id": job.id, "status": job.status},
        actor=user.username,
    )
    return job


@router.post("/print/test", response_model=PrintJobOut)
def print_test(
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> PrintJobOut:
    job = print_service.enqueue_test(session)
    audit_service.record(
        session,
        "print.test",
        entity_type="printer",
        entity_id=0,
        payload={"job_id": job.id, "status": job.status},
        actor=user.username,
    )
    return job


@router.get("/print/jobs", response_model=list[PrintJobOut])
def print_jobs(
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[PrintJobOut]:
    return print_service.list_jobs(session, limit)


@router.post("/print/jobs/{job_id}/retry", response_model=PrintJobOut)
def retry_print_job(
    job_id: str,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> PrintJobOut:
    job = print_service.retry_job(session, job_id)
    audit_service.record(
        session,
        "print.retry",
        entity_type="printer",
        entity_id=0,
        payload={"job_id": job.id, "status": job.status},
        actor=user.username,
    )
    return job
